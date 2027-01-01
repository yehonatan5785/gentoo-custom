#!/usr/bin/env python3
"""Flashlark — Qt6 USB image writer for Linux.

Run normally for the GUI. The --worker mode runs via PolicyKit as root.
Never run the GUI itself as root.
"""

import argparse
import fcntl
import json
import os
import re
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import time

CHUNK = 4 * 1024 * 1024
# Linux amd64 block-device ioctls from linux/fs.h.
BLKGETSIZE64 = 0x80081272
BLKGETDISKSEQ = 0x80081280
APP_NAME = 'Flashlark'


def lsblk():
    command = ['lsblk', '--json', '--bytes', '--output',
               'PATH,NAME,TYPE,SIZE,MODEL,TRAN,RM,HOTPLUG,RO,MOUNTPOINTS,FSTYPE,MAJ:MIN']
    return json.loads(subprocess.check_output(command, text=True))['blockdevices']


def children(node):
    yield node
    for item in node.get('children') or []:
        yield from children(item)


def is_usb_disk(node):
    return node.get('type') == 'disk' and str(node.get('tran') or '').lower() == 'usb' and not bool(int(node.get('ro') or 0))


def device_number(node):
    major, minor = map(int, node['maj:min'].split(':'))
    return os.makedev(major, minor)


def sysfs_path(node):
    number = device_number(node)
    return Path('/sys/dev/block') / f'{os.major(number)}:{os.minor(number)}'


def disk_sequence(node):
    info = os.stat(node['path'])
    if not stat.S_ISBLK(info.st_mode) or info.st_rdev != device_number(node):
        raise RuntimeError('USB device identity changed.')
    sequence = int((sysfs_path(node) / 'diskseq').read_text().strip())
    if sequence <= 0:
        raise RuntimeError('USB disk sequence is unavailable.')
    return sequence


def available_devices():
    devices = []
    for node in lsblk():
        if not is_usb_disk(node):
            continue
        try:
            node['diskseq'] = disk_sequence(node)
        except (OSError, RuntimeError, ValueError, KeyError):
            continue
        devices.append(node)
    return devices


def human_size(size):
    value = float(size)
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if value < 1024 or unit == 'TiB':
            return f'{value:.1f} {unit}' if unit != 'B' else f'{int(value)} B'
        value /= 1024


def emit(kind, **kwargs):
    print(json.dumps({'event': kind, **kwargs}), flush=True)


def source_fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def mountpoints(disk):
    return {mount for node in children(disk)
            for mount in (node.get('mountpoints') or []) if mount}


def validate_target(device, sequence, image, source):
    if not device.startswith('/dev/'):
        raise RuntimeError('The destination must be a /dev/ block device.')
    matches = [x for x in available_devices()
               if x['path'] == device and x['diskseq'] == sequence]
    if len(matches) != 1:
        raise RuntimeError('USB identity changed or is unavailable. Refresh and select it again.')
    disk = matches[0]
    image_info = os.fstat(source.fileno())
    if not stat.S_ISREG(image_info.st_mode):
        raise RuntimeError('The image must be a regular file.')
    if image_info.st_size <= 0 or image_info.st_size > int(disk['size']):
        raise RuntimeError('The image is empty or larger than the USB device.')
    all_nodes = list(children(disk))
    numbers = {device_number(node) for node in all_nodes}
    # Fail closed for complex storage stacks and multi-device filesystems.
    protected_types = {'btrfs', 'zfs_member', 'linux_raid_member',
                       'LVM2_member', 'crypto_LUKS', 'bcache'}
    for node in all_nodes:
        if node.get('type') not in {'disk', 'part'}:
            raise RuntimeError('Destination is part of a storage stack.')
        if any((sysfs_path(node) / 'holders').iterdir()):
            raise RuntimeError('Destination has active block-device holders.')
        if node.get('fstype') in protected_types:
            raise RuntimeError('Destination contains a protected storage signature.')
    # Automatic unmount is limited to conventional removable-media locations.
    for mount in mountpoints(disk):
        if not mount.startswith(('/run/media/', '/media/')):
            raise RuntimeError('Destination has a mount outside removable-media directories.')
    if image_info.st_dev in numbers:
        raise RuntimeError('The image file is stored on the selected USB disk.')
    # Unlike the old version, unavailable swap information aborts the operation.
    with open('/proc/swaps', encoding='utf-8') as stream:
        for line in list(stream)[1:]:
            if not line.strip():
                continue
            name = line.split()[0]
            name = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), name)
            info = os.stat(name)
            if (stat.S_ISBLK(info.st_mode) and info.st_rdev in numbers
                    or info.st_dev in numbers):
                raise RuntimeError('Destination is in use as swap.')
    result = subprocess.run(
        ['findmnt', '-n', '-o', 'SOURCE', '--target', image],
        capture_output=True, text=True, check=True)
    mount_source = result.stdout.strip()
    if not mount_source:
        raise RuntimeError('Cannot determine the source image filesystem.')
    if mount_source.startswith('/dev/'):
        info = os.stat(mount_source.split('[')[0])
        if stat.S_ISBLK(info.st_mode) and info.st_rdev in numbers:
            raise RuntimeError('The image file is stored on the selected USB disk.')
    return disk


def unmount_target(disk):
    numbers = {node['maj:min'] for node in children(disk)}
    for mount in sorted(mountpoints(disk), key=len, reverse=True):
        if disk_sequence(disk) != disk['diskseq']:
            raise RuntimeError('USB identity changed before unmounting.')
        current = subprocess.run(
            ['findmnt', '-n', '-o', 'MAJ:MIN', '--mountpoint', mount],
            capture_output=True, text=True, check=True).stdout.strip()
        if current not in numbers:
            raise RuntimeError('Mount no longer belongs to the confirmed USB drive.')
        emit('message', text=f'Unmounting {mount}')
        subprocess.run(['umount', '--', mount], check=True)


def ioctl_u64(fd, command):
    value = bytearray(8)
    fcntl.ioctl(fd, command, value, True)
    return struct.unpack('=Q', value)[0]


def read_exact(read, size):
    data = bytearray()
    while len(data) < size:
        chunk = read(size - len(data))
        if not chunk:
            raise RuntimeError('Unexpected end of data.')
        data.extend(chunk)
    return data


def worker(image, device, sequence, verify):
    if os.geteuid() != 0:
        raise RuntimeError('Administrator authorisation is required to write the USB device.')
    image = os.path.realpath(image)
    with os.fdopen(os.open(image, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW),
                   'rb', buffering=0) as source:
        initial = source_fingerprint(os.fstat(source.fileno()))
        size = initial[2]
        disk = validate_target(device, sequence, image, source)
        emit('message', text=f'Writing {os.path.basename(image)} to {disk["path"]} ({human_size(size)})')
        unmount_target(disk)
        disk = validate_target(device, sequence, image, source)
        if mountpoints(disk):
            raise RuntimeError('Destination is still mounted.')
        output = os.open(device, os.O_RDWR | os.O_EXCL | os.O_NOFOLLOW)
        try:
            info = os.fstat(output)
            if not stat.S_ISBLK(info.st_mode) or info.st_rdev != device_number(disk):
                raise RuntimeError('Opened destination is not the confirmed USB device.')
            if ioctl_u64(output, BLKGETDISKSEQ) != sequence:
                raise RuntimeError('Opened USB disk has changed. No data written.')
            if size > ioctl_u64(output, BLKGETSIZE64):
                raise RuntimeError('Image is larger than the opened device.')
            if source_fingerprint(os.fstat(source.fileno())) != initial:
                raise RuntimeError('Source image changed before writing.')
            done = 0
            start = time.monotonic()
            while done < size:
                data = read_exact(source.read, min(CHUNK, size - done))
                written = 0
                while written < len(data):
                    n = os.write(output, data[written:])
                    if n <= 0:
                        raise OSError('USB write returned zero bytes')
                    written += n
                done += written
                elapsed = max(time.monotonic() - start, 0.001)
                emit('progress', phase='write', done=done, total=size, speed=done / elapsed)
            emit('phase', phase='flush')
            emit('message', text='Flushing all writes to the USB device…')
            os.fsync(output)
            if source_fingerprint(os.fstat(source.fileno())) != initial:
                raise RuntimeError('Source image changed during writing. Do not trust this USB stick.')
            emit('message', text='Write completed and synchronised.')
            if verify:
                emit('phase', phase='verify')
                emit('message', text='Verifying every written byte against the original image…')
                # Verify through the same exclusive descriptor, never a reopened path.
                source.seek(0)
                os.lseek(output, 0, os.SEEK_SET)
                compared = 0
                start = time.monotonic()
                while compared < size:
                    expected = read_exact(source.read, min(CHUNK, size - compared))
                    actual = read_exact(lambda n: os.read(output, n), len(expected))
                    if actual != expected:
                        raise RuntimeError(f'VERIFICATION FAILED at offset {compared:,}. Do not trust this USB stick.')
                    compared += len(expected)
                    elapsed = max(time.monotonic() - start, 0.001)
                    emit('progress', phase='verify', done=compared, total=size, speed=compared / elapsed)
                if source_fingerprint(os.fstat(source.fileno())) != initial:
                    raise RuntimeError('Source image changed during verification.')
                emit('message', text='Verification passed: the USB matches the ISO byte for byte.')
            emit('complete', verified=verify)
        finally:
            os.close(output)


def parse_disk_activity(text):
    fields = [int(value) for value in text.split()]
    if len(fields) < 11 or any(value < 0 for value in fields):
        raise ValueError('Invalid disk activity counters.')
    # Linux disk statistics count sectors in 512-byte units, regardless
    # of the logical block size of the particular USB device.
    return fields[2] * 512, fields[6] * 512, fields[8]


def read_disk_activity(path, sequence):
    if int((path / 'diskseq').read_text().strip()) != sequence:
        raise RuntimeError('USB identity changed.')
    counters = parse_disk_activity((path / 'stat').read_text())
    if int((path / 'diskseq').read_text().strip()) != sequence:
        raise RuntimeError('USB identity changed during sampling.')
    return counters


def disk_activity_rates(previous, current, interval):
    if interval <= 0 or any(current[i] < previous[i] for i in (0, 1)):
        raise ValueError('Disk activity counters reset.')
    return ((current[0] - previous[0]) / interval,
            (current[1] - previous[1]) / interval)


def gui():
    from PySide6.QtCore import Qt, QProcess, QTimer
    from PySide6.QtGui import QPainter
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog,
        QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
        QPushButton, QProgressBar, QTextEdit, QVBoxLayout, QWidget, QInputDialog)
    try:
        from flashlark_frameless import apply_user_qt_style, install_frameless_titlebar
    except ImportError:
        import sysconfig
        sys.path.append(sysconfig.get_path('purelib'))
        from flashlark_frameless import apply_user_qt_style, install_frameless_titlebar
    try:
        from flashlark_frost_activation import (
            finish_process_local_frost,
            prepare_process_local_frost,
            process_local_kvantum_theme,
        )
    except ImportError:
        def prepare_process_local_frost():
            return None

        def finish_process_local_frost(_state):
            return None

        def process_local_kvantum_theme():
            return None

    class ActivityGraph(QWidget):
        def __init__(self):
            super().__init__()
            self.history = []
            self.setMinimumHeight(42)
            self.setMaximumHeight(42)
            self.setAccessibleName('Recent USB disk throughput')

        def clear(self):
            self.history.clear()
            self.update()

        def push(self, rate):
            self.history = (self.history + [max(0.0, rate)])[-30:]
            self.update()

        def paintEvent(self, event):
            painter = QPainter(self)
            # Leave the graph background transparent with the frameless
            # translucent window. The host supplies the palette fallback for
            # styles without Kvantum; only the activity bars need painting.
            if not self.window().testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground):
                painter.fillRect(self.rect(), self.palette().base())
            peak = max([1.0, *self.history])
            width = self.width() / 30
            for i, rate in enumerate(self.history, 30 - len(self.history)):
                if rate <= 0:
                    continue
                height = max(1, int(rate / peak * (self.height() - 4)))
                x = int(i * width)
                painter.fillRect(x, self.height() - height, max(1, int(width) - 2),
                                 height, self.palette().highlight())
            painter.end()

    class Window(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle('Flashlark — USB Image Writer')
            self.resize(690, 620)
            self.worker_process = None
            self.pending = ''
            self.running = False
            self.activity_path = None
            self.activity_seq = None
            self.activity_baseline = None
            self.activity_previous = None
            self.activity_started = None
            self.activity_timer = QTimer(self)
            self.activity_timer.setInterval(1000)
            self.activity_timer.timeout.connect(self.update_activity)
            main = QWidget()
            self.setCentralWidget(main)
            layout = QVBoxLayout(main)
            layout.setSpacing(15)
            title = QLabel('Flashlark')
            font = title.font(); font.setPointSize(22); font.setBold(True); title.setFont(font)
            layout.addWidget(title)
            subtitle = QLabel('Create a bootable USB drive from an ISO or IMG file.')
            layout.addWidget(subtitle)
            form = QFormLayout()
            image_row = QHBoxLayout()
            self.image_input = QLineEdit()
            self.image_input.setPlaceholderText('Choose an .iso or .img file')
            self.browse_button = QPushButton('Browse…')
            self.browse_button.clicked.connect(self.browse)
            image_row.addWidget(self.image_input, 1); image_row.addWidget(self.browse_button)
            form.addRow('Image:', image_row)
            device_row = QHBoxLayout()
            self.device_input = QComboBox()
            self.device_input.setMinimumWidth(300)
            self.refresh_button = QPushButton('Refresh')
            self.refresh_button.clicked.connect(self.refresh)
            device_row.addWidget(self.device_input, 1); device_row.addWidget(self.refresh_button)
            form.addRow('USB drive:', device_row)
            layout.addLayout(form)
            self.verify = QCheckBox('Verify written image byte for byte (recommended)')
            self.verify.setChecked(True)
            layout.addWidget(self.verify)
            warning = QLabel('⚠ All data on the selected USB drive will be permanently erased.')
            warning.setStyleSheet('color: #b45c19; font-weight: bold;')
            layout.addWidget(warning)
            self.phase = QLabel('Ready to write')
            layout.addWidget(self.phase)
            self.progress = QProgressBar()
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            layout.addWidget(self.progress)
            self.status = QLabel('Ready')
            layout.addWidget(self.status)
            layout.addWidget(QLabel('USB activity — last 30 seconds (combined read/write, auto-scaled)'))
            self.activity_graph = ActivityGraph()
            layout.addWidget(self.activity_graph)
            self.activity_label = QLabel('Activity monitoring starts when writing begins.')
            self.activity_label.setWordWrap(True)
            layout.addWidget(self.activity_label)
            self.activity_total = QLabel('')
            self.activity_total.setWordWrap(True)
            layout.addWidget(self.activity_total)
            self.log = QTextEdit()
            self.log.setReadOnly(True)
            layout.addWidget(self.log, 1)
            row = QHBoxLayout()
            row.addStretch()
            self.start_button = QPushButton('Write USB image')
            self.start_button.setMinimumHeight(38)
            self.start_button.clicked.connect(self.start)
            row.addWidget(self.start_button)
            layout.addLayout(row)
            self.refresh()
            install_frameless_titlebar(self, 'Flashlark — USB Image Writer')

        def update_activity(self):
            if not self.running or self.activity_path is None:
                return
            now = time.monotonic()
            seconds = int(now - self.activity_started)
            elapsed = f'{seconds // 60:02d}:{seconds % 60:02d}'
            try:
                current = read_disk_activity(self.activity_path, self.activity_seq)
                if self.activity_baseline is None:
                    self.activity_baseline = current
                if self.activity_previous is None:
                    read_rate = write_rate = 0.0
                else:
                    earlier, timestamp = self.activity_previous
                    read_rate, write_rate = disk_activity_rates(earlier, current, now - timestamp)
                    self.activity_graph.push(read_rate + write_rate)
                self.activity_previous = (current, now)
                self.activity_label.setText(
                    f'Write: {human_size(write_rate)}/s  |  Read: {human_size(read_rate)}/s'
                    f'  |  I/O in flight: {current[2]}  |  Elapsed: {elapsed}')
                received = current[0] - self.activity_baseline[0]
                sent = current[1] - self.activity_baseline[1]
                self.activity_total.setText(
                    f'Kernel-reported totals: {human_size(sent)} written, {human_size(received)} read')
            except (OSError, RuntimeError, ValueError):
                self.activity_previous = None
                self.activity_baseline = None
                self.activity_graph.clear()
                self.activity_label.setText(f'Device activity unavailable  |  Elapsed: {elapsed}')
                self.activity_total.clear()

        def browse(self):
            path, _ = QFileDialog.getOpenFileName(self, 'Choose ISO/IMG', str(Path.home()),
                                                  'Disk images (*.iso *.img *.raw *.bin);;All files (*)')
            if path:
                self.image_input.setText(path)

        def refresh(self):
            previous = self.device_input.currentData()
            self.device_input.clear()
            try:
                for item in available_devices():
                    path = item.get('path') or ''
                    model = (item.get('model') or 'USB drive').strip()
                    self.device_input.addItem(f'{path} — {model} — {human_size(item["size"])}', [path, item["diskseq"]])
                for i in range(self.device_input.count()):
                    if self.device_input.itemData(i) == previous:
                        self.device_input.setCurrentIndex(i)
                        break
                if self.device_input.count() == 0:
                    self.status.setText('No writable USB disks detected. Plug one in and click Refresh.')
            except Exception as exc:
                QMessageBox.warning(self, 'USB detection failed', str(exc))

        def start(self):
            image = self.image_input.text().strip()
            selection = self.device_input.currentData()
            if not os.path.isfile(image) or not selection:
                QMessageBox.warning(self, 'Missing selection', 'Select an existing image and a USB disk.')
                return
            device, sequence = selection
            try:
                size = os.stat(image).st_size
                disks = [x for x in available_devices()
                         if x.get('path') == device and x.get('diskseq') == sequence]
                if len(disks) != 1 or size == 0 or size > int(disks[0]['size']):
                    raise ValueError('Invalid image or device capacity.')
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Cannot write', str(exc))
                return
            response = QMessageBox.warning(self, 'ERASE USB DRIVE',
                f'Permanently erase EVERYTHING on {device}?\n\n'
                f'Device: {self.device_input.currentText()}\n'
                f'Image: {image}\n\nThis cannot be undone.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if response != QMessageBox.StandardButton.Yes:
                return
            answer, accepted = QInputDialog.getText(self, 'Final confirmation',
                f'Type ERASE to confirm that {device} can be overwritten:')
            if not accepted or answer != 'ERASE':
                return
            if not shutil.which('pkexec'):
                QMessageBox.critical(self, 'PolicyKit unavailable',
                    'pkexec is required. Install sys-auth/polkit and ensure a graphical authentication agent is running.')
                return
            self.log.clear()
            self.pending = ''
            self.progress.setRange(0, 0)
            self.phase.setText('Waiting for authorisation')
            self.running = True
            self.activity_path = sysfs_path(disks[0])
            self.activity_seq = sequence
            self.activity_baseline = None
            self.activity_previous = None
            self.activity_started = time.monotonic()
            self.activity_graph.clear()
            self.update_activity()
            self.activity_timer.start()
            self.browse_button.setEnabled(False)
            self.refresh_button.setEnabled(False)
            self.start_button.setEnabled(False)
            self.device_input.setEnabled(False)
            self.image_input.setEnabled(False)
            self.verify.setEnabled(False)
            self.worker_process = QProcess(self)
            self.worker_process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
            self.worker_process.readyReadStandardOutput.connect(self.read_stdout)
            self.worker_process.readyReadStandardError.connect(self.read_stderr)
            self.worker_process.finished.connect(self.finished)
            script = os.path.realpath(__file__)
            args = [sys.executable, script, '--worker', '--image', image,
                    '--device', device, '--diskseq', str(sequence)]
            if self.verify.isChecked():
                args.append('--verify')
            self.status.setText('Waiting for administrator authorisation…')
            self.worker_process.start('pkexec', args)
            if not self.worker_process.waitForStarted(3000):
                self.log.append('Could not start pkexec.')
                self.finished(-1, None)

        def read_stdout(self):
            data = bytes(self.worker_process.readAllStandardOutput()).decode('utf-8', errors='replace')
            self.pending += data
            while '\n' in self.pending:
                line, self.pending = self.pending.split('\n', 1)
                try:
                    event = json.loads(line)
                except ValueError:
                    self.log.append(line)
                    continue
                kind = event.get('event')
                if kind == 'message':
                    self.log.append(event['text'])
                    self.status.setText(event['text'])
                elif kind == 'phase':
                    if event.get('phase') == 'flush':
                        self.phase.setText('Flushing buffered writes — do not remove the USB')
                        self.progress.setRange(0, 0)
                    elif event.get('phase') == 'verify':
                        self.phase.setText('Verifying image')
                        self.progress.setRange(0, 100)
                        self.progress.setValue(0)
                        self.progress.setFormat('Verification %p%')
                elif kind == 'progress':
                    total = max(int(event.get('total', 1)), 1)
                    done = int(event.get('done', 0))
                    percent = min(100, int(done * 100 / total))
                    verifying = event.get('phase') == 'verify'
                    self.phase.setText('Verifying image' if verifying else 'Writing image')
                    self.progress.setRange(0, 100)
                    self.progress.setFormat('Verification %p%' if verifying else 'Writing %p%')
                    self.progress.setValue(percent)
                    phase = 'Verifying' if verifying else 'Writing'
                    speed = human_size(event.get('speed', 0)) + '/s'
                    self.status.setText(f'{phase}: {percent}% — {human_size(done)} / {human_size(total)} — {speed}')
                elif kind == 'complete':
                    self.status.setText('Finished successfully' + (' — verified' if event.get('verified') else ''))

        def read_stderr(self):
            data = bytes(self.worker_process.readAllStandardError()).decode('utf-8', errors='replace')
            if data.strip():
                self.log.append(data.strip())

        def finished(self, code, _status):
            if not self.running:
                return
            self.read_stdout()
            self.read_stderr()
            self.update_activity()
            self.activity_timer.stop()
            self.running = False
            self.browse_button.setEnabled(True)
            self.refresh_button.setEnabled(True)
            self.start_button.setEnabled(True)
            self.device_input.setEnabled(True)
            self.image_input.setEnabled(True)
            self.verify.setEnabled(True)
            self.progress.setRange(0, 100)
            if code == 0:
                self.phase.setText('Complete — safe to remove')
                self.progress.setFormat('Complete %p%')
                self.progress.setValue(100)
                self.status.setText('Successfully written' + (' and verified.' if self.verify.isChecked() else '.'))
                QMessageBox.information(self, 'Flash completed', self.status.text() + '\nYou can now safely remove the USB drive.')
            else:
                self.phase.setText('Operation failed')
                self.progress.setFormat('Failed')
                self.progress.setValue(0)
                self.status.setText(f'Failed (exit status {code}). See log.')
                QMessageBox.critical(self, 'Flash failed', 'USB image writing did not complete.\nThe USB may be unusable until rewritten.\n\nCheck the log.')
            self.refresh()

        def closeEvent(self, event):
            if self.running:
                QMessageBox.warning(self, 'Write in progress',
                                    'Do not close Flashlark while the USB is being written or verified.')
                event.ignore()
            else:
                event.accept()

    frost_activation = prepare_process_local_frost()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    process_theme = process_local_kvantum_theme()
    if process_theme:
        app.setProperty('FlashLark.ProcessLocalKvantumTheme', process_theme)
    apply_user_qt_style(app)
    finish_process_local_frost(frost_activation)
    window = Window()
    window.show()
    sys.exit(app.exec())


def main():
    parser = argparse.ArgumentParser(description='Flashlark USB image writer')
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--image')
    parser.add_argument('--device')
    parser.add_argument('--diskseq', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.worker:
        try:
            if not args.image or not args.device or not args.diskseq:
                raise RuntimeError('Missing image/device identity')
            worker(args.image, args.device, args.diskseq, args.verify)
        except Exception as exc:
            emit('message', text=f'ERROR: {exc}')
            sys.exit(1)
    else:
        if os.geteuid() == 0:
            parser.error('Run the Flashlark GUI as your normal user, not root.')
        gui()


if __name__ == '__main__':
    main()
