import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from py65.devices.mpu6502 import MPU


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
ASM6F = os.environ.get("ASM6F", "asm6f")

# Clean-room note: keep byte sequences in this file synthetic. Do not add
# sequences copied from, diffed against, traced from, or otherwise derived from
# original/proprietary FDS BIOS binaries or disassemblies.

PUBLIC_API = {
    "Delay131": 0xE149,
    "Delayms": 0xE153,
    "DisPFObj": 0xE161,
    "EnPFObj": 0xE16B,
    "DisObj": 0xE171,
    "EnObj": 0xE178,
    "DisPF": 0xE17E,
    "EnPF": 0xE185,
    "NMI": 0xE18B,
    "VINTWait": 0xE1B2,
    "IRQ": 0xE1C7,
    "LoadFiles": 0xE1F8,
    "AppendFile": 0xE237,
    "WriteFile": 0xE239,
    "CheckFileCount": 0xE2B7,
    "AdjustFileCount": 0xE2BB,
    "SetFileCount1": 0xE301,
    "SetFileCount": 0xE305,
    "GetDiskInfo": 0xE32A,
    "AddYtoPtr0A": 0xE3DA,
    "GetHardCodedPointers": 0xE3E7,
    "GetHardCodedPointersWriteProtected": 0xE3EA,
    "CheckDiskHeader": 0xE445,
    "GetNumFiles": 0xE484,
    "SetNumFiles": 0xE492,
    "FileMatchTest": 0xE4A0,
    "SkipFiles": 0xE4DA,
    "LoadData": 0xE4F9,
    "ReadData": 0xE506,
    "SaveData": 0xE5B5,
    "WaitForDriveReady": 0xE64D,
    "StopMotor": 0xE685,
    "CheckBlockType": 0xE68F,
    "WriteBlockType": 0xE6B0,
    "StartXfer": 0xE6E3,
    "EndOfBlockRead": 0xE706,
    "EndOfBlkWrite": 0xE729,
    "XferDone": 0xE778,
    "Xfer1stByte": 0xE794,
    "XferByte": 0xE7A3,
    "VRAMStructWrite": 0xE7BB,
    "FetchDirectPtr": 0xE844,
    "WriteVRAMBuffers": 0xE86A,
    "ReadIndividualVRAMBytes": 0xE8B3,
    "PrepareVRAMString": 0xE8D2,
    "PrepareVRAMStrings": 0xE8E1,
    "GetVRAMBufferByte": 0xE94F,
    "Pixel2NamConv": 0xE97D,
    "Nam2PixelConv": 0xE997,
    "Random": 0xE9B1,
    "SpriteDMA": 0xE9C8,
    "CounterLogic": 0xE9D3,
    "ReadPads": 0xE9EB,
    "ReadDownPads": 0xEA1A,
    "ReadOrDownPads": 0xEA1F,
    "ReadDownVerifyPads": 0xEA36,
    "ReadOrDownVerifyPads": 0xEA4C,
    "ReadDownExpPads": 0xEA68,
    "VRAMFill": 0xEA84,
    "MemFill": 0xEAD2,
    "SetScroll": 0xEAEA,
    "JumpEngine": 0xEAFD,
    "ReadKeyboard": 0xEB13,
    "LoadTileset": 0xEBAF,
    "UploadObject": 0xEC22,
    "StartMotor": 0xEE17,
}


def assemble():
    tempdir = Path(tempfile.mkdtemp(prefix="freedisksysrom-test-"))
    shutil.copytree(SRC, tempdir / "src")
    subprocess.run(
        [ASM6F, "-l", "freedisksys.asm"],
        cwd=tempdir / "src",
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    rom = (tempdir / "src" / "freedisksys.bin").read_bytes()
    listing = (tempdir / "src" / "freedisksys.lst").read_text()
    shutil.rmtree(tempdir)
    return rom, listing


def labels_from_listing(listing):
    labels = {}
    for line in listing.splitlines():
        match = re.match(r"^0([0-9A-F]{4}).*?\b([A-Za-z_][A-Za-z0-9_]*):", line)
        if match:
            labels[match.group(2)] = int(match.group(1), 16)
    return labels


def asm_value(token):
    token = token.strip()
    if token.startswith("#"):
        token = token[1:]
    if token.startswith("$"):
        return int(token[1:], 16)
    if token.startswith("%"):
        return int(token[1:], 2)
    return int(token, 10)


def constants_from_source(path):
    constants = {}
    for line in path.read_text().splitlines():
        line = line.split(";", 1)[0]
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s+EQU\s+(\S+)", line)
        if match:
            constants[match.group(1)] = asm_value(match.group(2))
    return constants


def db_bytes_after_label(path, label):
    source = path.read_text()
    match = re.search(rf"^{label}:\s*\n\s*DB\s+([^\n]+)", source, re.MULTILINE)
    if not match:
        raise AssertionError(f"{label} DB bytes not found")
    return [asm_value(part.strip()) for part in match.group(1).split(",")]


def run_subroutine(rom, address, setup=None, max_steps=10000):
    memory = [0] * 0x10000
    memory[0xE000:0x10000] = rom
    sentinel = 0x0200
    return_address = sentinel - 1
    memory[0x01FE] = return_address & 0xFF
    memory[0x01FF] = return_address >> 8
    mpu = MPU(memory=memory, pc=address)
    mpu.sp = 0xFD
    if setup:
        setup(mpu, memory)
    for _ in range(max_steps):
        if mpu.pc == sentinel:
            return mpu, memory
        mpu.step()
    raise AssertionError(f"subroutine at ${address:04X} did not return")


def run_subroutine_with_memory(rom, address, memory, setup=None, max_steps=10000):
    memory[0xE000:0x10000] = rom
    sentinel = 0x0200
    return_address = sentinel - 1
    memory[0x01FE] = return_address & 0xFF
    memory[0x01FF] = return_address >> 8
    mpu = MPU(memory=memory, pc=address)
    if hasattr(memory, "attach_mpu"):
        memory.attach_mpu(mpu)
    mpu.sp = 0xFD
    if setup:
        setup(mpu, memory)
    for _ in range(max_steps):
        if mpu.pc == sentinel:
            return mpu, memory
        mpu.step()
    raise AssertionError(f"subroutine at ${address:04X} did not return")


def run_program(rom, pc, sentinel, setup, max_steps=50000):
    memory = [0] * 0x10000
    memory[0xE000:0x10000] = rom
    mpu = MPU(memory=memory, pc=pc)
    if setup:
        setup(mpu, memory)
    for _ in range(max_steps):
        if mpu.pc == sentinel:
            return mpu, memory
        mpu.step()
    raise AssertionError(f"program at ${pc:04X} did not reach ${sentinel:04X}")


class TracingMemory(list):
    def __init__(self, trace_addresses):
        super().__init__([0] * 0x10000)
        self.trace_addresses = set(trace_addresses)
        self.writes = []

    def __setitem__(self, key, value):
        if isinstance(key, slice):
            super().__setitem__(key, value)
            return
        value &= 0xFF
        if key in self.trace_addresses:
            self.writes.append((key, value))
        super().__setitem__(key, value)


class DiskReadMemory(TracingMemory):
    def __init__(self, stream, trace_addresses=()):
        super().__init__([0x4025, *trace_addresses])
        self.stream = list(stream)
        self.reads = []
        self[0x4033] = 0x80

    def __getitem__(self, key):
        if isinstance(key, slice):
            return super().__getitem__(key)
        if key == 0x4030:
            self.reads.append(key)
            return 0x80
        if key == 0x4031:
            self.reads.append(key)
            if not self.stream:
                return 0x00
            return self.stream.pop(0) & 0xFF
        return super().__getitem__(key)


class EndOfHeadAfterStreamDiskReadMemory(DiskReadMemory):
    def __getitem__(self, key):
        if isinstance(key, slice):
            return super().__getitem__(key)
        if key == 0x4030:
            self.reads.append(key)
            return 0x80 if self.stream else 0x40
        return super().__getitem__(key)


class InitiallyUnreadyDiskReadMemory(DiskReadMemory):
    def __init__(self, stream, unready_reads=2, trace_addresses=()):
        super().__init__(stream, trace_addresses)
        self.unready_reads = unready_reads
        self.drive_status_reads = 0

    def __getitem__(self, key):
        if isinstance(key, slice):
            return super().__getitem__(key)
        if key == 0x4030:
            self.reads.append(key)
            return 0x00 if self.unready_reads else 0x80
        if key == 0x4032:
            self.drive_status_reads += 1
            if self.unready_reads:
                self.unready_reads -= 1
                return 0x02
            return 0x00
        return super().__getitem__(key)


class StalledDiskTransferMemory(TracingMemory):
    def __init__(self, disk_status=0x00, drive_status=0x02):
        super().__init__([0x4024, 0x4025])
        self.disk_status = disk_status
        self.drive_status = drive_status
        self.disk_status_reads = 0
        self.drive_status_reads = 0
        self.read_data_reads = 0

    def __getitem__(self, key):
        if isinstance(key, slice):
            return super().__getitem__(key)
        if key == 0x4030:
            self.disk_status_reads += 1
            return self.disk_status
        if key == 0x4031:
            self.read_data_reads += 1
            return 0x00
        if key == 0x4032:
            self.drive_status_reads += 1
            return self.drive_status
        return super().__getitem__(key)


class PpuStatusTraceDiskReadMemory(DiskReadMemory):
    def __init__(self, stream, trace_addresses=(), ppu_status_values=()):
        super().__init__(stream, trace_addresses)
        self.events = []
        self.ppu_status_values = list(ppu_status_values)

    def __getitem__(self, key):
        if not isinstance(key, slice) and key == 0x2002:
            value = self.ppu_status_values.pop(0) if self.ppu_status_values else 0x80
            self.events.append(("read", key, value))
            return value
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if not isinstance(key, slice):
            value &= 0xFF
            if key in self.trace_addresses:
                self.events.append(("write", key, value))
        super().__setitem__(key, value)


class NoVblankAfterFirstPpuStatusDiskReadMemory(PpuStatusTraceDiskReadMemory):
    def __init__(self, stream, trace_addresses=()):
        super().__init__(stream, trace_addresses)
        self.ppu_status_reads = 0

    def __getitem__(self, key):
        if not isinstance(key, slice) and key == 0x2002:
            value = 0x80 if self.ppu_status_reads == 0 else 0x00
            self.ppu_status_reads += 1
            self.events.append(("read", key, value))
            return value
        return super().__getitem__(key)


class JoypadMemory(list):
    SERIAL_BUTTONS = {
        "A": 0x01,
        "B": 0x02,
        "Select": 0x04,
        "Start": 0x08,
        "Up": 0x10,
        "Down": 0x20,
        "Left": 0x40,
        "Right": 0x80,
    }

    def __init__(self, pad1=0, pad2=0, exp1=0, exp2=0):
        super().__init__([0] * 0x10000)
        self.pad1 = pad1
        self.pad2 = pad2
        self.exp1 = exp1
        self.exp2 = exp2
        self.strobe = 0
        self.index1 = 0
        self.index2 = 0

    def __getitem__(self, key):
        if isinstance(key, slice):
            return super().__getitem__(key)
        if key == 0x4016:
            value, self.index1 = self._read_port(self.pad1, self.exp1, self.index1)
            return value
        if key == 0x4017:
            value, self.index2 = self._read_port(self.pad2, self.exp2, self.index2)
            return value
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if isinstance(key, slice):
            super().__setitem__(key, value)
            return
        value &= 0xFF
        if key == 0x4016:
            old = self.strobe
            self.strobe = value & 0x01
            if old and not self.strobe:
                self.index1 = 0
                self.index2 = 0
        super().__setitem__(key, value)

    def _read_port(self, built_in, expansion, index):
        bit = index if index < 8 else 7
        value = ((built_in >> bit) & 0x01) | (((expansion >> bit) & 0x01) << 1)
        if not self.strobe:
            index += 1
        return value, index


class InterruptGuardDiskReadMemory(DiskReadMemory):
    def __init__(self, stream, trace_addresses=()):
        super().__init__(stream, trace_addresses)
        self.mpu = None
        self.transfer_irq_write_i_flags = []
        self.transfer_irq_write_nmi_flags = []
        self.transfer_status_read_i_flags = []
        self.ppuctrl_write_i_flags = []

    def attach_mpu(self, mpu):
        self.mpu = mpu

    def _interrupts_disabled(self):
        if self.mpu is None:
            return None
        return bool(self.mpu.p & 0x04)

    def __getitem__(self, key):
        if not isinstance(key, slice) and key == 0x4030:
            self.transfer_status_read_i_flags.append(self._interrupts_disabled())
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if not isinstance(key, slice) and key == 0x2000:
            self.ppuctrl_write_i_flags.append(self._interrupts_disabled())
        if not isinstance(key, slice) and key == 0x4025 and (value & 0x80):
            self.transfer_irq_write_i_flags.append(self._interrupts_disabled())
            self.transfer_irq_write_nmi_flags.append(bool(self[0x2000] & 0x80))
        super().__setitem__(key, value)


class RetryDiskReadMemory(DiskReadMemory):
    def __init__(self, streams, trace_addresses=()):
        super().__init__(streams[0], trace_addresses)
        self.streams = [list(stream) for stream in streams]
        self.stream_index = 0
        self.stopped = False

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        if not isinstance(key, slice) and key == 0x4025:
            if (value & 0x03) == 0x03:
                self.stopped = True
            elif self.stopped and (value & 0x01) and not (value & 0x02) and self.stream_index + 1 < len(self.streams):
                self.stream_index += 1
                self.stream = list(self.streams[self.stream_index])
                self.stopped = False


class RetryEndOfHeadAfterStreamDiskReadMemory(RetryDiskReadMemory):
    def __getitem__(self, key):
        if isinstance(key, slice):
            return super().__getitem__(key)
        if key == 0x4030:
            self.reads.append(key)
            return 0x80 if self.stream else 0x40
        return super().__getitem__(key)


class MotorRestartDiskReadMemory(DiskReadMemory):
    def __init__(self, reset_stream, current_stream, trace_addresses=()):
        super().__init__(current_stream, trace_addresses)
        self.reset_stream = list(reset_stream)
        self.motor_off_writes = []

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        if not isinstance(key, slice) and key == 0x4025 and not (value & 0x01):
            self.motor_off_writes.append(value)
            self.stream = list(self.reset_stream)


def run_program_with_memory(rom, pc, sentinel, memory, setup, max_steps=50000):
    memory[0xE000:0x10000] = rom
    mpu = MPU(memory=memory, pc=pc)
    if hasattr(memory, "attach_mpu"):
        memory.attach_mpu(mpu)
    if setup:
        setup(mpu, memory)
    for _ in range(max_steps):
        if mpu.pc == sentinel:
            return mpu, memory
        mpu.step()
    raise AssertionError(f"program at ${pc:04X} did not reach ${sentinel:04X}")


def assert_event_subsequence(testcase, events, expected):
    position = 0
    for event in events:
        if event == expected[position]:
            position += 1
            if position == len(expected):
                return
    testcase.fail(f"event subsequence not found: {expected!r}")


class RomBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom, cls.listing = assemble()
        cls.labels = labels_from_listing(cls.listing)

    def test_rom_is_exactly_one_fds_bios_bank(self):
        self.assertEqual(len(self.rom), 8192)

    def test_public_api_addresses_are_stable(self):
        for label, expected in PUBLIC_API.items():
            with self.subTest(label=label):
                self.assertEqual(self.labels[label], expected)

    def test_interrupt_vectors_point_to_bios_handlers(self):
        vectors = {
            "NMI": int.from_bytes(self.rom[0x1FFA:0x1FFC], "little"),
            "RESET": int.from_bytes(self.rom[0x1FFC:0x1FFE], "little"),
            "IRQ": int.from_bytes(self.rom[0x1FFE:0x2000], "little"),
        }
        self.assertEqual(vectors["NMI"], self.labels["NMI"])
        self.assertEqual(vectors["RESET"], self.labels["RESET"])
        self.assertEqual(vectors["IRQ"], self.labels["IRQ"])


class NesdevStaticCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.constants = constants_from_source(SRC / "freedisksys.asm")

    def test_fds_register_addresses_match_nesdev(self):
        expected = {
            "IRQLOW": 0x4020,
            "IRQHIGH": 0x4021,
            "IRQCTRL": 0x4022,
            "MASTERIO": 0x4023,
            "WRITEDATA": 0x4024,
            "FDSCTRL": 0x4025,
            "EXTCONNWR": 0x4026,
            "DISKSTATUS": 0x4030,
            "READDATA": 0x4031,
            "DRIVESTATUS": 0x4032,
            "EXTCONNRD": 0x4033,
        }
        for name, value in expected.items():
            with self.subTest(name=name):
                self.assertEqual(self.constants[name], value)

    def test_bios_error_codes_match_nesdev(self):
        expected = {
            "OK": 0x00,
            "DISK_NOT_SET": 0x01,
            "POWER_SUPPLY_FAILURE": 0x02,
            "WRITE_PROTECTED": 0x03,
            "WRONG_MAKER_ID": 0x04,
            "WRONG_GAME": 0x05,
            "WRONG_GAME_VER": 0x06,
            "WRONG_SIDE_NUM": 0x07,
            "WRONG_DISK_NUM": 0x08,
            "WRONG_ADDL_DISK_ID1": 0x09,
            "WRONG_ADDL_DISK_ID2": 0x10,
            "WRONG_SIGNATURE": 0x21,
            "BLOCK_TYPE_1_EXPECTED": 0x22,
            "BLOCK_TYPE_2_EXPECTED": 0x23,
            "BLOCK_TYPE_3_EXPECTED": 0x24,
            "BLOCK_TYPE_4_EXPECTED": 0x25,
            "BLOCK_FAILED_CRC": 0x27,
            "EOF_READ": 0x28,
            "EOF_WRITE": 0x29,
            "DISK_FULL": 0x30,
            "FILE_COUNT_TOO_LARGE": 0x31,
            "FILE_NOT_FOUND": 0x40,
        }
        for name, value in expected.items():
            with self.subTest(name=name):
                self.assertEqual(self.constants[name], value)

    def test_disk_info_signature_matches_nesdev_block1_string(self):
        self.assertEqual(
            bytes(db_bytes_after_label(SRC / "diskio_private.asm", "DiskSignature")),
            b"*NINTENDO-HVC*",
        )


class CpuRoutineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom, cls.listing = assemble()
        cls.labels = labels_from_listing(cls.listing)

    def test_add_y_to_pointer_0a(self):
        def setup(mpu, memory):
            memory[0x000A] = 0xF0
            memory[0x000B] = 0x12
            mpu.y = 0x20

        _, memory = run_subroutine(self.rom, self.labels["AddYtoPtr0A"], setup)
        self.assertEqual(memory[0x000A], 0x10)
        self.assertEqual(memory[0x000B], 0x13)

    def test_file_match_test_matches_explicit_file_id(self):
        memory = DiskReadMemory(
            [0x00, 0x04] + [0x00] * 8 + [0x34, 0x12, 0x78, 0x56, 0x01] + [0x91, 0x88]
        )

        def setup(mpu, memory):
            memory[0x0002] = 0x00
            memory[0x0003] = 0x04
            memory[0x000E] = 0x02
            memory[0x00FA] = 0x04
            memory[0x0400:0x0404] = [0x02, 0x03, 0x04, 0xFF]

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["FileMatchTest"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x0007], 0x04)
        self.assertEqual(memory[0x000A], 0x34)
        self.assertEqual(memory[0x000B], 0x12)
        self.assertEqual(memory[0x0004], 0x78)
        self.assertEqual(memory[0x0005], 0x56)
        self.assertEqual(memory[0x000D], 0x01)
        self.assertEqual(memory[0x0009], 0x00)
        self.assertEqual(memory[0x000E], 0x03)

    def test_check_block_type_then_file_match_test_reads_current_header(self):
        memory = DiskReadMemory(
            [0x03, 0x00, 0x04] + [0x00] * 8 + [0x34, 0x12, 0x78, 0x56, 0x01] + [0x91, 0x88]
        )
        program = [
            0xA9, 0x03,              # LDA #3
            0x20,
            self.labels["CheckBlockType"] & 0xFF,
            self.labels["CheckBlockType"] >> 8,
            0xD0, 0x03,              # BNE finish
            0x20,
            self.labels["FileMatchTest"] & 0xFF,
            self.labels["FileMatchTest"] >> 8,
            0x8D, 0x00, 0x03,        # finish: STA $0300
            0xA5, 0x09,              # LDA $09
            0x8D, 0x01, 0x03,        # STA $0301
            0xA5, 0x0E,              # LDA $0E
            0x8D, 0x02, 0x03,        # STA $0302
            0x4C, 0x00, 0x91,
        ]

        def setup(mpu, memory):
            memory[0x0002] = 0x00
            memory[0x0003] = 0x04
            memory[0x000E] = 0x02
            memory[0x00FA] = 0x04
            memory[0x0400:0x0404] = [0x02, 0x03, 0x04, 0xFF]
            memory[0x9000:0x9000 + len(program)] = program

        _, memory = run_program_with_memory(
            self.rom,
            0x9000,
            0x9100,
            memory,
            setup,
        )
        self.assertEqual(memory[0x0300], 0x00)
        self.assertEqual(memory[0x0007], 0x04)
        self.assertEqual(memory[0x0301], 0x00)
        self.assertEqual(memory[0x0302], 0x03)

    def test_file_match_test_rejects_missing_file_id(self):
        memory = DiskReadMemory(
            [0x00, 0x05] + [0x00] * 8 + [0x34, 0x12, 0x01, 0x00, 0x00] + [0x91, 0x88]
        )

        def setup(mpu, memory):
            memory[0x0002] = 0x00
            memory[0x0003] = 0x04
            memory[0x000E] = 0x02
            memory[0x00FA] = 0x04
            memory[0x0400:0x0404] = [0x02, 0x03, 0x04, 0xFF]

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["FileMatchTest"],
            memory,
            setup,
        )
        self.assertEqual(memory[0x0007], 0x05)
        self.assertEqual(memory[0x0009], 0xFF)
        self.assertEqual(memory[0x000E], 0x02)

    def test_read_pads_packs_up_as_bios_compatible_bit(self):
        memory = JoypadMemory(pad1=JoypadMemory.SERIAL_BUTTONS["Up"])

        _, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadPads"],
            memory,
        )

        self.assertEqual(memory[0x00F5], 0x08)
        self.assertEqual(memory[0x00F6], 0x00)
        self.assertEqual(memory[0x0000], 0x00)
        self.assertEqual(memory[0x0001], 0x00)

    def test_read_pads_packs_start_separately_from_up(self):
        memory = JoypadMemory(pad1=JoypadMemory.SERIAL_BUTTONS["Start"])

        _, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadPads"],
            memory,
        )

        self.assertEqual(memory[0x00F5], 0x10)

    def test_read_down_pads_reports_bios_compatible_up_transition(self):
        memory = JoypadMemory(pad1=JoypadMemory.SERIAL_BUTTONS["Up"])

        _, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadDownPads"],
            memory,
        )

        self.assertEqual(memory[0x00F5], 0x08)
        self.assertEqual(memory[0x00F7], 0x08)

    def test_file_match_test_matches_boot_file_id(self):
        memory = DiskReadMemory(
            [0x00, 0x03] + [0x00] * 8 + [0x34, 0x12, 0x01, 0x00, 0x00] + [0x91, 0x88]
        )

        def setup(mpu, memory):
            memory[0x0002] = 0x00
            memory[0x0003] = 0x04
            memory[0x0008] = 0x03
            memory[0x000E] = 0x02
            memory[0x00FA] = 0x04
            memory[0x0400] = 0xFF

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["FileMatchTest"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x0007], 0x03)
        self.assertEqual(memory[0x0009], 0x00)
        self.assertEqual(memory[0x000E], 0x03)

    def test_load_files_reports_missing_explicit_file_id(self):
        disk_id = [0x01, 0x5A, 0x45, 0x4C, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        disk_header = [0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88]
        file_amount = [0x02, 0x01, 0x91, 0x88]
        file_header = [0x03, 0x00, 0x02] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88]
        file_data = [0x04, 0xA5, 0x91, 0x88]
        stream = disk_header + file_amount + file_header + file_data
        memory = RetryEndOfHeadAfterStreamDiskReadMemory([stream, stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
        ]

        def setup(_, memory):
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0423] = [0x02, 0x03, 0xFF]
            memory[0x8000:0x8000 + len(program)] = program

        mpu, memory = run_program_with_memory(
            self.rom,
            0x8000,
            0x8007,
            memory,
            setup,
            max_steps=20000,
        )
        self.assertEqual(mpu.a, 0x40)
        self.assertEqual(mpu.y, 0x01)
        self.assertEqual(memory[0x6000], 0xA5)

    def test_load_files_reads_requested_hidden_file_beyond_reported_count(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = (
            [0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, 0x07] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88] +
            [0x03, 0x01, 0x08] + [0x00] * 8 + [0x01, 0x60, 0x06, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x91, 0x88]
        )
        memory = RetryEndOfHeadAfterStreamDiskReadMemory([stream, stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
        ]

        def setup(_, memory):
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [0x08, 0xFF]
            memory[0x8000:0x8000 + len(program)] = program

        mpu, memory = run_program_with_memory(
            self.rom,
            0x8000,
            0x8007,
            memory,
            setup,
            max_steps=30000,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x01)
        self.assertEqual(memory[0x6001:0x6007], [0x10, 0x11, 0x12, 0x13, 0x14, 0x15])

    def test_load_files_low_stack_uses_only_requested_mark_slots(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = (
            [0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, 0x10] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88] +
            [0x03, 0x01, 0x20] + [0x00] * 8 + [0x01, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xB6, 0x91, 0x88]
        )
        memory = RetryEndOfHeadAfterStreamDiskReadMemory([stream, stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
        ]

        def setup(mpu, memory):
            mpu.sp = 0x23
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x010D:0x0115] = [0xCC] * 8
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0423] = [0x10, 0x20, 0xFF]
            memory[0x8000:0x8000 + len(program)] = program

        mpu, memory = run_program_with_memory(
            self.rom,
            0x8000,
            0x8007,
            memory,
            setup,
            max_steps=30000,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x02)
        self.assertEqual(memory[0x6000:0x6002], [0xA5, 0xB6])
        self.assertNotEqual(memory[0x010D:0x0115], [0x00] * 8)

    def test_load_files_duplicate_explicit_ids_continue_to_hidden_physical_file(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x07
        stream = (
            [0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88] +
            [0x03, 0x01, file_id] + [0x00] * 8 + [0x01, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xB6, 0x91, 0x88]
        )
        memory = RetryEndOfHeadAfterStreamDiskReadMemory([stream, stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
        ]

        def setup(_, memory):
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0423] = [file_id, file_id, 0xFF]
            memory[0x8000:0x8000 + len(program)] = program

        mpu, memory = run_program_with_memory(
            self.rom,
            0x8000,
            0x8007,
            memory,
            setup,
            max_steps=30000,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x02)
        self.assertEqual(memory[0x6000:0x6002], [0xA5, 0xB6])

    def test_load_files_boot_list_does_not_scan_hidden_files_beyond_reported_count(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = (
            [0x01] + signature + disk_id + [0x08] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, 0x07] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88] +
            [0x03, 0x01, 0x08] + [0x00] * 8 + [0x01, 0x60, 0x06, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x91, 0x88]
        )
        memory = RetryEndOfHeadAfterStreamDiskReadMemory([stream, stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
        ]

        def setup(_, memory):
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x0400:0x040A] = disk_id
            memory[0x0420] = 0xFF
            memory[0x8000:0x8000 + len(program)] = program

        mpu, memory = run_program_with_memory(
            self.rom,
            0x8000,
            0x8007,
            memory,
            setup,
            max_steps=30000,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x01)
        self.assertEqual(memory[0x6000], 0xA5)
        self.assertEqual(memory[0x6001:0x6007], [0x00] * 6)

    def test_reset_initializes_nmi_action_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x0100], 0xC0)

    def test_reset_initializes_irq_action_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x0101] = 0x5A
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x0101], 0x80)

    def test_reset_leaves_nmi_disabled_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x00FF], 0x00)
        self.assertEqual(memory[0x2000], 0x00)

    def test_nmi_acknowledges_without_dispatch_when_nmis_are_masked(self):
        memory = TracingMemory([0x2002])

        def setup(mpu, memory):
            mpu.a = 0x5A
            mpu.sp = 0xFC
            memory[0x0100] = 0xC0
            memory[0x00FF] = 0x00
            memory[0x2000] = 0x00
            memory[0x01FD] = 0x24
            memory[0x01FE] = 0x00
            memory[0x01FF] = 0x90
            memory[0x2002] = 0x80
            memory[0xDFF6] = 0x00
            memory[0xDFF7] = 0x91
            memory[0x9100] = 0x00

        mpu, memory = run_program_with_memory(
            self.rom,
            self.labels["NMI"],
            0x9000,
            memory,
            setup,
            max_steps=20,
        )
        self.assertEqual(mpu.a, 0x5A)
        self.assertEqual(memory[0x0100], 0xC0)

    def test_nmi_acknowledges_without_dispatch_during_xfer_byte(self):
        memory = TracingMemory([0x2002])
        interrupted_pc = self.labels["XferByteImpl"] + 0x10

        def setup(mpu, memory):
            mpu.a = 0xA5
            mpu.sp = 0xFC
            memory[0x0100] = 0xC0
            memory[0x00FF] = 0x80
            memory[0x2000] = 0x80
            memory[0x01FD] = 0x24
            memory[0x01FE] = interrupted_pc & 0xFF
            memory[0x01FF] = interrupted_pc >> 8
            memory[0x2002] = 0x80
            memory[0xDFFA] = 0x00
            memory[0xDFFB] = 0x91
            memory[0x9100] = 0x00

        mpu, _ = run_program_with_memory(
            self.rom,
            self.labels["NMI"],
            interrupted_pc,
            memory,
            setup,
            max_steps=30,
        )
        self.assertEqual(mpu.a, 0xA5)

    def test_reset_draws_loading_screen_before_loading_boot_files(self):
        memory = PpuStatusTraceDiskReadMemory(
            [],
            trace_addresses=(0x2001, 0x2006, 0x2007),
        )

        def setup(_, memory):
            memory[0x4032] = 0x00

        _, memory = run_program_with_memory(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            memory,
            setup,
            max_steps=50000,
        )

        assert_event_subsequence(
            self,
            memory.events,
            [
                ("write", 0x2006, 0x3F),
                ("write", 0x2006, 0x00),
                ("write", 0x2007, 0x0F),
                ("write", 0x2007, 0x30),
                ("write", 0x2007, 0x30),
                ("write", 0x2007, 0x30),
            ],
        )
        assert_event_subsequence(
            self,
            memory.events,
            [
                ("write", 0x2006, 0x21),
                ("write", 0x2006, 0xCA),
                ("write", 0x2007, 23),  # N
                ("write", 0x2007, 24),  # O
                ("write", 0x2007, 32),  # W
                ("write", 0x2007, 36),  # space
                ("write", 0x2007, 21),  # L
                ("write", 0x2007, 24),  # O
                ("write", 0x2007, 10),  # A
                ("write", 0x2007, 13),  # D
                ("write", 0x2007, 18),  # I
                ("write", 0x2007, 23),  # N
                ("write", 0x2007, 16),  # G
            ],
        )
        self.assertIn(("write", 0x2001, 0x0E), memory.events)

    def test_reset_enables_fds_master_io_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x4023], 0x83)

    def test_reset_initializes_external_connector_output_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x00F9], 0xFF)
        self.assertEqual(memory[0x4026], 0xFF)

    def test_reset_initializes_fds_audio_envelope_registers_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x4080], 0x80)
        self.assertEqual(memory[0x408A], 0xE8)

    def test_reset_initializes_apu_sound_registers_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80
            memory[0x4010] = 0xFF

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertEqual(memory[0x4010], 0x00)
        self.assertEqual(memory[0x4015], 0x0F)
        self.assertEqual(memory[0x4017], 0xC0)

    def test_reset_clears_program_zero_page_and_stack_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x0000:0x0800] = [0xA5] * 0x0800
            memory[0x0102] = 0x00
            memory[0x0103] = 0x00
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertTrue(all(value == 0x00 for value in memory[0x0000:0x00F9]))
        self.assertTrue(all(value == 0x00 for value in memory[0x0104:0x01FE]))
        self.assertTrue(all(value == 0x00 for value in memory[0x0303:0x0800]))

    def test_reset_initializes_sprite_dma_buffer_offscreen_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x0000:0x0800] = [0x5A] * 0x0800
            memory[0x0102] = 0x00
            memory[0x0103] = 0x00
            memory[0x2002] = 0x80

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            self.labels["LoadFiles"],
            setup,
        )
        self.assertTrue(all(value == 0xFF for value in memory[0x0200:0x0300]))

    def test_reset_waits_for_inserted_disk_before_loading_boot_files(self):
        def setup(_, memory):
            memory[0x2002] = 0x80
            memory[0x4032] = 0x01

        with self.assertRaises(AssertionError):
            run_program(
                self.rom,
                self.labels["RESET"],
                self.labels["LoadFiles"],
                setup,
                max_steps=1000,
            )

    def test_game_reset_leaves_nmi_disabled_until_game_handler_runs(self):
        def setup(_, memory):
            memory[0x2002] = 0x80
            memory[0x0102] = 0x35
            memory[0x0103] = 0xAC
            memory[0xDFFC] = 0x00
            memory[0xDFFD] = 0x90

        _, memory = run_program(
            self.rom,
            self.labels["RESET"],
            0x9000,
            setup,
        )
        self.assertEqual(memory[0x00FF], 0x10)
        self.assertEqual(memory[0x2000], 0x10)

    def test_game_reset_clears_interrupt_disable_flag_before_game_handler_runs(self):
        def setup(_, memory):
            memory[0x2002] = 0x80
            memory[0x0102] = 0x35
            memory[0x0103] = 0xAC
            memory[0xDFFC] = 0x00
            memory[0xDFFD] = 0x90

        mpu, _ = run_program(
            self.rom,
            self.labels["RESET"],
            0x9000,
            setup,
        )
        self.assertEqual(mpu.p & 0x04, 0x00)

    def test_start_motor_keeps_drive_on_and_unreset(self):
        def setup(_, memory):
            memory[0x00FA] = 0x2E

        _, memory = run_subroutine(self.rom, self.labels["StartMotor"], setup)
        self.assertEqual(memory[0x00FA], 0x2D)
        self.assertEqual(memory[0x4025], 0x2D)

    def test_start_xfer_enables_transfer_crc_and_keeps_drive_on(self):
        def setup(_, memory):
            memory[0x00FA] = 0x2F

        _, memory = run_subroutine(self.rom, self.labels["StartXfer"], setup)
        self.assertEqual(memory[0x00FA], 0xED)
        self.assertEqual(memory[0x4025], 0xED)

    def test_start_xfer_resets_crc_before_enabling_transfer_crc(self):
        memory = TracingMemory([0x4025])

        def setup(_, memory):
            memory[0x00FA] = 0xEF

        _, memory = run_subroutine_with_memory(self.rom, self.labels["StartXfer"], memory, setup)

        self.assertEqual(memory.writes, [(0x4025, 0xAD), (0x4025, 0xED)])

    def test_stop_motor_disables_transfer_irq_enable(self):
        def setup(_, memory):
            memory[0x00FA] = 0xAD

        _, memory = run_subroutine(self.rom, self.labels["StopMotor"], setup)
        self.assertEqual(memory[0x00FA], 0x2F)
        self.assertEqual(memory[0x4025], 0x2F)

    def test_vram_struct_write_calls_substructure_and_resumes_parent(self):
        memory = TracingMemory([0x2007])
        program = [
            0x20,
            self.labels["VRAMStructWrite"] & 0xFF,
            self.labels["VRAMStructWrite"] >> 8,
            0x00,
            0x04,
            0x4C,
            0x00,
            0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x0408] = [
                0x4C, 0x20, 0x04,
                0x20, 0x02, 0x01, 0x33,
                0xFF,
            ]
            memory[0x0420:0x0426] = [0x20, 0x00, 0x02, 0x11, 0x22, 0x60]

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, [0x11, 0x22, 0x33])

    def test_vram_struct_write_call_return_crosses_256_byte_boundary(self):
        memory = TracingMemory([0x2007])
        program = [
            0x20,
            self.labels["VRAMStructWrite"] & 0xFF,
            self.labels["VRAMStructWrite"] >> 8,
            0x00,
            0x04,
            0x4C,
            0x00,
            0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            offset = 0x0400
            for _ in range(3):
                memory[offset:offset + 64] = [0x20, 0x00, 61] + [0x10] * 61
                offset += 64
            memory[offset:offset + 61] = [0x20, 0x00, 58] + [0x20] * 58
            offset += 61
            self.assertEqual(offset, 0x04FD)
            memory[offset:offset + 3] = [0x4C, 0x20, 0x05]
            memory[0x0500:0x0505] = [0x20, 0x02, 0x01, 0x33, 0xFF]
            memory[0x0520:0x0526] = [0x20, 0x01, 0x02, 0x11, 0x22, 0x60]

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=30000)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes[-3:], [0x11, 0x22, 0x33])

    def test_vram_struct_write_copy_structure_crosses_256_byte_boundary(self):
        memory = TracingMemory([0x2007])
        program = [
            0x20,
            self.labels["VRAMStructWrite"] & 0xFF,
            self.labels["VRAMStructWrite"] >> 8,
            0x00,
            0x04,
            0xEA,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            offset = 0x0400
            for _ in range(3):
                memory[offset:offset + 64] = [0x20, 0x00, 61] + [0x10] * 61
                offset += 64
            memory[offset:offset + 61] = [0x20, 0x00, 58] + [0x20] * 58
            offset += 61
            self.assertEqual(offset, 0x04FD)
            memory[0x04FD:0x0504] = [0x20, 0x02, 0x03, 0x11, 0x22, 0x33, 0xFF]

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=30000)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes[-3:], [0x11, 0x22, 0x33])

    def test_vram_struct_write_terminator_in_substructure_restores_call_stack(self):
        memory = TracingMemory([0x2007])
        program = [
            0x20,
            self.labels["VRAMStructWrite"] & 0xFF,
            self.labels["VRAMStructWrite"] >> 8,
            0x00,
            0x04,
            0x4C,
            0x00,
            0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x0403] = [0x4C, 0x20, 0x04]
            memory[0x0420:0x0425] = [0x20, 0x00, 0x01, 0x44, 0xFF]

        mpu, memory = run_program_with_memory(
            self.rom,
            0x9000,
            0x9100,
            memory,
            setup,
        )
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, [0x44])
        self.assertEqual(mpu.sp, 0xFF)

    def test_vram_struct_write_fill_mode_writes_repeated_byte(self):
        memory = TracingMemory([0x2007])
        program = [
            0x20,
            self.labels["VRAMStructWrite"] & 0xFF,
            self.labels["VRAMStructWrite"] >> 8,
            0x00,
            0x04,
            0x4C,
            0x00,
            0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            # fill mode: bit6=1, length=3, data byte=$AA; followed by copy length=2
            memory[0x0400:0x040A] = [
                0x20, 0x00, 0x43, 0xAA,   # $2000, fill, 3, fill_byte=$AA
                0x20, 0x10, 0x02, 0x11, 0x22,  # $2010, copy, 2, $11,$22
                0xFF,                      # terminator
            ]

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, [0xAA, 0xAA, 0xAA, 0x11, 0x22])

    def test_vram_struct_write_fill_mode_zero_length_means_64(self):
        memory = TracingMemory([0x2007])
        program = [
            0x20,
            self.labels["VRAMStructWrite"] & 0xFF,
            self.labels["VRAMStructWrite"] >> 8,
            0x00,
            0x04,
            0x4C,
            0x00,
            0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            # fill mode: bit6=1, length=0 (meaning 64), data byte=$BB; then terminator
            memory[0x0400:0x0404] = [0x20, 0x00, 0x40, 0xBB]
            memory[0x0404] = 0xFF

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, [0xBB] * 64)

    def test_prepare_vram_strings_zero_width_nibble_expands_to_16_tiles(self):
        program = [
            0xA9, 0x20,        # high VRAM address
            0xA2, 0x40,        # low VRAM address
            0x20,
            self.labels["PrepareVRAMStrings"] & 0xFF,
            self.labels["PrepareVRAMStrings"] >> 8,
            0x00,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        row = list(range(0x10, 0x20))

        def setup(_, memory):
            memory[0x0300] = 0x7D
            memory[0x0301] = 0x00
            memory[0x0302] = 0xFF
            memory[0x0400:0x0411] = [0x10] + row
            memory[0x9000:0x9000 + len(program)] = program

        mpu, memory = run_program(self.rom, 0x9000, 0x9100, setup)
        self.assertEqual(mpu.a, 0xFF)
        self.assertEqual(memory[0x0301], 0x13)
        self.assertEqual(memory[0x0302:0x0305], [0x20, 0x40, 0x10])
        self.assertEqual(memory[0x0305:0x0315], row)
        self.assertEqual(memory[0x0315], 0xFF)

    def test_prepare_vram_strings_zero_height_nibble_expands_to_16_rows(self):
        program = [
            0xA9, 0x20,        # high VRAM address
            0xA2, 0x40,        # low VRAM address
            0x20,
            self.labels["PrepareVRAMStrings"] & 0xFF,
            self.labels["PrepareVRAMStrings"] >> 8,
            0x00,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        column = list(range(0x10, 0x20))

        def setup(_, memory):
            memory[0x0300] = 0x7D
            memory[0x0301] = 0x00
            memory[0x0302] = 0xFF
            memory[0x0400:0x0411] = [0x01] + column
            memory[0x9000:0x9000 + len(program)] = program

        mpu, memory = run_program(self.rom, 0x9000, 0x9100, setup)
        self.assertEqual(mpu.a, 0xFF)
        self.assertEqual(memory[0x0301], 0x40)
        self.assertEqual(memory[0x0302:0x0306], [0x20, 0x40, 0x01, 0x10])
        self.assertEqual(memory[0x0306:0x030A], [0x20, 0x60, 0x01, 0x11])
        self.assertEqual(memory[0x0342], 0xFF)

    def test_load_tileset_mode2_write_preserves_transfer_direction(self):
        memory = TracingMemory([0x2007])
        program = [
            0xA9, 0x08,        # mode 2, write, fill bit clear
            0xA0, 0x00,        # high VRAM address
            0xA2, 0x01,        # one tile
            0x20,
            self.labels["LoadTileset"] & 0xFF,
            self.labels["LoadTileset"] >> 8,
            0x00,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        data = [0x81, 0x42, 0x24, 0x18, 0x18, 0x24, 0x42, 0x81]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x0408] = data
            memory[0x2002] = 0x80

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, [0x00] * 8 + data)

    def test_load_tileset_mode3_write_preserves_transfer_direction(self):
        memory = TracingMemory([0x2007])
        program = [
            0xA9, 0x0C,        # mode 3, write, fill bit clear
            0xA0, 0x00,
            0xA2, 0x01,
            0x20,
            self.labels["LoadTileset"] & 0xFF,
            self.labels["LoadTileset"] >> 8,
            0x00,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        data = [0x18, 0x3C, 0x7E, 0xFF, 0xFF, 0x7E, 0x3C, 0x18]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x0408] = data
            memory[0x2002] = 0x80

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, data + data)

    def test_load_tileset_disables_rendering_and_preserves_ppu_state(self):
        memory = TracingMemory([0x2000, 0x2001, 0x2005, 0x2007])
        program = [
            0xA9, 0x00,        # mode 0, write, fill bit clear
            0xA0, 0x00,
            0xA2, 0x01,
            0x20,
            self.labels["LoadTileset"] & 0xFF,
            self.labels["LoadTileset"] >> 8,
            0x00,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        data = list(range(0x10, 0x20))

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x0410] = data
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x00FE] = 0x1E
            memory[0x2001] = 0x1E
            memory[0x00FD] = 0x34
            memory[0x00FC] = 0x56
            memory[0x2002] = 0x80
            memory.writes.clear()

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)
        self.assertEqual(memory[0x00FF], 0xB4)
        self.assertEqual(memory[0x2000], 0xB4)
        self.assertEqual(memory[0x00FE], 0x1E)
        self.assertEqual(memory[0x2001], 0x1E)
        self.assertIn((0x2000, 0x30), memory.writes)
        self.assertIn((0x2001, 0x06), memory.writes)
        self.assertEqual(memory.writes[-4:], [
            (0x2005, 0x34),
            (0x2005, 0x56),
            (0x2000, 0xB4),
            (0x2001, 0x1E),
        ])
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(ppudata_writes, data)

    def test_vram_fill_nametable_with_zero_attribute_does_not_fill_pattern_table(self):
        memory = TracingMemory([0x2007])
        program = [
            0xA9, 0x24,        # nametable at $2400
            0xA2, 0xF4,        # nametable fill byte
            0xA0, 0x00,        # attribute fill byte
            0x20,
            self.labels["VRAMFill"] & 0xFF,
            self.labels["VRAMFill"] >> 8,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=20000)
        ppudata_writes = [value for address, value in memory.writes if address == 0x2007]
        self.assertEqual(len(ppudata_writes), 1024)
        self.assertEqual(ppudata_writes[:960], [0xF4] * 960)
        self.assertEqual(ppudata_writes[960:], [0x00] * 64)

    def test_check_disk_header_reads_valid_signature_block(self):
        disk_id = [0x01, 0x5A, 0x45, 0x4C, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = [0x00, 0x80, 0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88]
        memory = EndOfHeadAfterStreamDiskReadMemory(stream)

        def setup(_, memory):
            memory[0x00FA] = 0x2D
            memory[0x0000] = 0x00
            memory[0x0001] = 0x04
            memory[0x0400:0x040A] = disk_id

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["CheckDiskHeader"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x0008], 0x03)

    def test_check_disk_header_starts_motor_and_waits_for_ready(self):
        disk_id = [0x01, 0x5A, 0x45, 0x4C, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = [0x00, 0x80, 0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88]
        memory = InitiallyUnreadyDiskReadMemory(stream, unready_reads=3)

        def setup(_, memory):
            memory[0x00FA] = 0x2E
            memory[0x0000] = 0x00
            memory[0x0001] = 0x04
            memory[0x0400:0x040A] = disk_id
            memory[0x4033] = 0x80

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["CheckDiskHeader"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertGreater(memory.drive_status_reads, 3)
        self.assertIn((0x4025, 0x2D), memory.writes)

    def test_load_files_retries_once_before_returning_an_error(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x00, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x03
        valid_stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88]
        )
        memory = RetryDiskReadMemory([[0x02], valid_stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory.writes.clear()

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x01)
        self.assertEqual(memory[0x6000], 0xA5)
        self.assertEqual(memory.stream_index, 1)

    def test_load_files_restarts_motor_before_reading_header(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x00, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x03
        valid_stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88]
        )
        stale_mid_disk_stream = [0x03, 0x00, file_id, 0x91, 0x88]
        memory = MotorRestartDiskReadMemory(valid_stream, stale_mid_disk_stream)
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0xAD
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory.writes.clear()

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x6000], 0xA5)
        self.assertTrue(memory.motor_off_writes)
        self.assertEqual(memory.motor_off_writes[0] & 0xC1, 0x00)

    def test_load_files_reports_missing_id_even_when_loaded_count_matches(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x00, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x02, 0x91, 0x88] +
            [0x03, 0x00, 0x02] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88] +
            [0x03, 0x01, 0x02] + [0x00] * 8 + [0x01, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xB6, 0x91, 0x88]
        )
        memory = RetryEndOfHeadAfterStreamDiskReadMemory([stream, stream])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0423] = [0x02, 0x03, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=80000)
        self.assertEqual(mpu.a, 0x40)
        self.assertEqual(mpu.y, 0x02)
        self.assertEqual(memory[0x6000:0x6002], [0xA5, 0xB6])

    def test_load_files_masks_transfer_irqs_and_preserves_irq_state(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x07
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88]
        )
        memory = InterruptGuardDiskReadMemory(stream, trace_addresses=[0x0100])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(mpu, memory):
            mpu.p &= ~0x04
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2E
            memory[0x0101] = 0xC0
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x01)
        self.assertEqual(mpu.p & 0x04, 0x00)
        self.assertEqual(memory[0x0101], 0xC0)
        self.assertTrue(memory.transfer_irq_write_i_flags)
        self.assertTrue(all(memory.transfer_irq_write_i_flags))
        self.assertTrue(memory.transfer_status_read_i_flags)
        self.assertTrue(all(memory.transfer_status_read_i_flags))

    def test_load_files_masks_nmis_and_preserves_ppuctrl_state(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x07
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88]
        )
        memory = InterruptGuardDiskReadMemory(stream, trace_addresses=[0x0100])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2E
            memory[0x0100] = 0xC0
            memory[0x00FF] = 0xB0
            memory[0x2000] = 0xB0
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory.writes.clear()

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x0100], 0xC0)
        self.assertEqual(memory[0x00FF], 0xB0)
        self.assertEqual(memory[0x2000], 0xB0)
        nmi_action_writes = [value for address, value in memory.writes if address == 0x0100]
        self.assertEqual(nmi_action_writes, [])
        self.assertTrue(memory.transfer_irq_write_nmi_flags)
        self.assertFalse(any(memory.transfer_irq_write_nmi_flags))

    def test_load_files_keeps_rendering_enabled_during_ram_load(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x07
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x02, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0x11, 0x22, 0x91, 0x88]
        )
        memory = InterruptGuardDiskReadMemory(stream, trace_addresses=[0x2000, 0x2001, 0x2005, 0x2007])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2E
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x00FE] = 0x1E
            memory[0x2001] = 0x1E
            memory[0x00FD] = 0x34
            memory[0x00FC] = 0x56
            memory[0x2002] = 0x80
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory.writes.clear()

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(mpu.y, 0x01)
        self.assertEqual(memory[0x6000:0x6002], [0x11, 0x22])
        self.assertNotIn((0x2001, 0x06), memory.writes)
        self.assertNotIn((0x2001, 0x1E), memory.writes)

    def test_load_files_keeps_rendering_disabled_after_vram_block(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x07
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x20, 0x02, 0x00, 0x01] + [0x91, 0x88] +
            [0x04, 0x11, 0x22, 0x91, 0x88]
        )
        memory = InterruptGuardDiskReadMemory(stream, trace_addresses=[0x2000, 0x2001, 0x2005, 0x2007])
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2E
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x00FE] = 0x1E
            memory[0x2001] = 0x1E
            memory[0x00FD] = 0x34
            memory[0x00FC] = 0x56
            memory[0x2002] = 0x80
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory.writes.clear()

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertEqual(mpu.a, 0x00)
        last_ppudata_index = max(index for index, write in enumerate(memory.writes) if write[0] == 0x2007)
        ppu_restore_index = max(
            index for index, write in enumerate(memory.writes)
            if write == (0x2000, 0x34)
        )
        self.assertLess(last_ppudata_index, ppu_restore_index)
        self.assertIn((0x2001, 0x06), memory.writes)
        self.assertNotIn((0x2001, 0x1E), memory.writes)

    def test_load_files_restores_ppuctrl_before_reenabling_irqs(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        file_id = 0x07
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [file_id] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, file_id] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88]
        )
        memory = InterruptGuardDiskReadMemory(stream)
        program = [
            0x20,
            self.labels["LoadFiles"] & 0xFF,
            self.labels["LoadFiles"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]

        def setup(mpu, memory):
            mpu.p &= ~0x04
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2E
            memory[0x00FF] = 0xB0
            memory[0x2000] = 0xB0
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0422] = [file_id, 0xFF]
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80

        run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=50000)
        self.assertTrue(memory.ppuctrl_write_i_flags)
        self.assertTrue(memory.ppuctrl_write_i_flags[-1])

    def test_load_data_checks_data_block_type_before_reading_payload(self):
        memory = DiskReadMemory([0x04, 0x11, 0x22, 0x91, 0x88])

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x60
            memory[0x000D] = 0x00
            memory[0x00FA] = 0x04

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["LoadData"],
            memory,
            setup,
        )

        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x6000:0x6002], [0x11, 0x22])

    def test_load_data_vram_returns_without_waiting_for_vblank_after_disk_read(self):
        memory = NoVblankAfterFirstPpuStatusDiskReadMemory(
            [0x04, 0x11, 0x22, 0x91, 0x88],
            trace_addresses=[0x2000, 0x2001, 0x2005, 0x2006, 0x2007],
        )

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x20
            memory[0x000D] = 0x01
            memory[0x00FA] = 0x04
            memory[0x00FC] = 0x56
            memory[0x00FD] = 0x34
            memory[0x00FE] = 0x1E
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x2001] = 0x1E

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["LoadData"],
            memory,
            setup,
            max_steps=5000,
        )

        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory.ppu_status_reads, 2)
        self.assertIn((0x2001, 0x1E), memory.writes)
        self.assertEqual(
            [event for event in memory.events if event[0] == "write" and event[1] == 0x2007],
            [("write", 0x2007, 0x11), ("write", 0x2007, 0x22)],
        )

    def test_low_level_loader_can_read_hidden_file_after_reported_count(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = (
            [0x01] + signature + disk_id + [0x03] + [0x00] * 30 + [0x91, 0x88] +
            [0x02, 0x01, 0x91, 0x88] +
            [0x03, 0x00, 0x07] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88] +
            [0x03, 0x01, 0x08] + [0x00] * 8 + [0x01, 0x60, 0x06, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x91, 0x88]
        )
        memory = EndOfHeadAfterStreamDiskReadMemory(stream)
        program = [
            0xA9, 0x00,              # LDA #0
            0x85, 0x0E,              # STA $0E
            0xA9, 0x00,              # LDA #<disk_id
            0x85, 0x00,              # STA $00
            0xA9, 0x04,              # LDA #>disk_id
            0x85, 0x01,              # STA $01
            0xA9, 0x20,              # LDA #<file_list
            0x85, 0x02,              # STA $02
            0xA9, 0x04,              # LDA #>file_list
            0x85, 0x03,              # STA $03
            0x20,
            self.labels["CheckDiskHeader"] & 0xFF,
            self.labels["CheckDiskHeader"] >> 8,
            0x20,
            self.labels["GetNumFiles"] & 0xFF,
            self.labels["GetNumFiles"] >> 8,
            0xA9, 0x02,              # LDA #2
            0x85, 0x06,              # STA $06
            0xA9, 0x03,              # loop: LDA #3
            0x20,
            self.labels["CheckBlockType"] & 0xFF,
            self.labels["CheckBlockType"] >> 8,
            0x20,
            self.labels["FileMatchTest"] & 0xFF,
            self.labels["FileMatchTest"] >> 8,
            0x20,
            self.labels["LoadData"] & 0xFF,
            self.labels["LoadData"] >> 8,
            0xC6, 0x06,              # DEC $06
            0xD0, 0xF1,              # BNE loop
            0x20,
            self.labels["XferDone"] & 0xFF,
            self.labels["XferDone"] >> 8,
            0x8D, 0x00, 0x03,        # finish: STA $0300
            0xA5, 0x0E,              # LDA $0E
            0x8D, 0x01, 0x03,        # STA $0301
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x00FA] = 0x2E
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0423] = [0x07, 0x08, 0xFF]
            memory[0x9000:0x9000 + len(program)] = program

        _, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=80000)

        self.assertEqual(memory[0x0300], 0x00)
        self.assertEqual(memory[0x0301], 0x02)
        self.assertEqual(memory[0x6000], 0xA5)
        self.assertEqual(memory[0x6001:0x6007], [0x10, 0x11, 0x12, 0x13, 0x14, 0x15])

    def test_read_data_reports_eof_before_storing_missing_ram_byte(self):
        memory = EndOfHeadAfterStreamDiskReadMemory([0x11])

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x60
            memory[0x000D] = 0x00
            memory[0x00FA] = 0x04

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadData"],
            memory,
            setup,
        )

        self.assertEqual(mpu.a, 0x28)
        self.assertEqual(memory[0x6000:0x6002], [0x11, 0x00])

    def test_end_of_block_read_reports_eof_when_crc_byte_missing(self):
        memory = EndOfHeadAfterStreamDiskReadMemory([0x91])

        def setup(_, memory):
            memory[0x00FA] = 0x04

        mpu, _ = run_subroutine_with_memory(
            self.rom,
            self.labels["EndOfBlockRead"],
            memory,
            setup,
        )

        self.assertEqual(mpu.a, 0x28)

    def test_xfer_done_ignores_end_of_head_after_completed_read(self):
        memory = EndOfHeadAfterStreamDiskReadMemory([])

        def setup(_, memory):
            memory[0x00FA] = 0x04

        mpu, _ = run_subroutine_with_memory(
            self.rom,
            self.labels["XferDone"],
            memory,
            setup,
        )

        self.assertEqual(mpu.a, 0x00)

    def test_read_data_to_vram_forces_ppu_increment_one(self):
        memory = DiskReadMemory([0x11, 0x22, 0x91, 0x88], trace_addresses=[0x2000, 0x2006, 0x2007])

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x20
            memory[0x000D] = 0x01
            memory[0x00FA] = 0x04
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x2002] = 0x80

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadData"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x00FF], 0xB4)
        self.assertEqual(memory[0x2000], 0xB4)
        self.assertIn((0x2000, 0x30), memory.writes)
        self.assertEqual([value for address, value in memory.writes if address == 0x2007], [0x11, 0x22])

    def test_read_data_to_vram_disables_rendering_and_preserves_ppu_state(self):
        memory = DiskReadMemory(
            [0x11, 0x22, 0x91, 0x88],
            trace_addresses=[0x2000, 0x2001, 0x2005, 0x2006, 0x2007],
        )

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x20
            memory[0x000D] = 0x01
            memory[0x00FA] = 0x04
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x00FE] = 0x1E
            memory[0x2001] = 0x1E
            memory[0x00FD] = 0x34
            memory[0x00FC] = 0x56
            memory[0x2002] = 0x80
            memory.writes.clear()

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadData"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x00FF], 0xB4)
        self.assertEqual(memory[0x2000], 0xB4)
        self.assertEqual(memory[0x00FE], 0x1E)
        self.assertEqual(memory[0x2001], 0x1E)
        self.assertIn((0x2000, 0x30), memory.writes)
        self.assertIn((0x2001, 0x06), memory.writes)
        self.assertEqual(memory.writes[-4:], [
            (0x2005, 0x34),
            (0x2005, 0x56),
            (0x2000, 0xB4),
            (0x2001, 0x1E),
        ])
        self.assertEqual([value for address, value in memory.writes if address == 0x2007], [0x11, 0x22])

    def test_read_data_to_vram_restores_rendering_without_waiting_after_block_trailer(self):
        memory = PpuStatusTraceDiskReadMemory(
            [0x11, 0x22, 0x91, 0x88],
            trace_addresses=[0x2000, 0x2001, 0x2005, 0x2006, 0x2007],
            ppu_status_values=[0x00, 0x00, 0x80],
        )

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x20
            memory[0x000D] = 0x01
            memory[0x00FA] = 0x04
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x00FE] = 0x1E
            memory[0x2001] = 0x1E
            memory[0x00FD] = 0x34
            memory[0x00FC] = 0x56
            memory.writes.clear()
            memory.events.clear()

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["ReadData"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        last_block_trailer_write = max(
            index for index, event in enumerate(memory.events)
            if event[0] == "write" and event[1] == 0x4025
        )
        rendering_restore = next(
            index for index, event in enumerate(memory.events)
            if event == ("write", 0x2001, 0x1E)
        )
        self.assertLess(last_block_trailer_write, rendering_restore)
        self.assertNotIn(("read", 0x2002, 0x80), memory.events)

    def test_read_data_to_vram_restores_ppu_before_reenabling_irqs(self):
        memory = InterruptGuardDiskReadMemory(
            [0x04, 0x11, 0x22, 0x91, 0x88],
            trace_addresses=[0x2000, 0x2001, 0x2005, 0x2006, 0x2007],
        )
        program = [
            0x58,                    # CLI
            0xA9, 0x04,              # LDA #$04
            0x20,
            self.labels["CheckBlockType"] & 0xFF,
            self.labels["CheckBlockType"] >> 8,
            0x20,
            self.labels["ReadData"] & 0xFF,
            self.labels["ReadData"] >> 8,
            0x08,                    # PHP
            0x68,                    # PLA
            0x8D, 0x00, 0x03,        # STA $0300
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x0009] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x20
            memory[0x000D] = 0x01
            memory[0x00FA] = 0x04
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x00FE] = 0x1E
            memory[0x2001] = 0x1E
            memory[0x00FD] = 0x34
            memory[0x00FC] = 0x56
            memory[0x2002] = 0x80
            memory.writes.clear()

        _, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)

        self.assertEqual(memory[0x0300] & 0x04, 0x00)
        self.assertTrue(memory.ppuctrl_write_i_flags)
        self.assertTrue(memory.ppuctrl_write_i_flags[-1])

    def test_save_data_from_vram_preserves_ppuctrl_shadow(self):
        memory = DiskReadMemory([0x91, 0x88], trace_addresses=[0x2000, 0x2006])

        def setup(_, memory):
            memory[0x0004] = 0x02
            memory[0x0005] = 0x00
            memory[0x000A] = 0x00
            memory[0x000B] = 0x20
            memory[0x000D] = 0x01
            memory[0x0002] = 0x00
            memory[0x0003] = 0x04
            memory[0x040B] = 0x02
            memory[0x040C] = 0x00
            memory[0x040E] = 0x00
            memory[0x040F] = 0x20
            memory[0x0410] = 0x01
            memory[0x00FA] = 0x00
            memory[0x00FF] = 0xB4
            memory[0x2000] = 0xB4
            memory[0x2007] = 0x5A

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["SaveData"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x00FF], 0xB4)
        self.assertEqual(memory[0x2000], 0xB4)
        self.assertIn((0x2000, 0xB0), memory.writes)

    def test_write_file_reads_existing_files_after_updating_count(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        existing_file_id = 0x07
        existing_stream = (
            [0x03, 0x00, existing_file_id] + [0x00] * 8 +
            [0x00, 0x60, 0x01, 0x00, 0x00] + [0x91, 0x88] +
            [0x04, 0xA5, 0x91, 0x88]
        )
        stream = (
            [0x00, 0x80, 0x01] + signature + disk_id + [existing_file_id] + [0x00] * 30 + [0x91, 0x88] +
            existing_stream
        )
        memory = DiskReadMemory(stream, trace_addresses=[0x4024])
        program = [
            0xA9, 0x01,  # overwrite file slot 1, leaving slot 0 intact
            0x20,
            self.labels["WriteFile"] & 0xFF,
            self.labels["WriteFile"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        new_header = [0x08] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00, 0x00, 0x60, 0x00]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0420 + len(new_header)] = new_header
            memory[0x6000] = 0x5A
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=80000)
        write_data = [value for address, value in memory.writes if address == 0x4024]

        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(
            write_data,
            [0x02, 0x02] +
            [0x03, 0x01] + new_header[:14] +
            [0x04, 0x5A],
        )
        self.assertEqual(memory.reads.count(0x4031), len(stream))

    def test_write_file_enables_crc_while_writing_bytes(self):
        disk_id = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        stream = [0x00, 0x80, 0x01] + signature + disk_id + [0x00] * 31 + [0x91, 0x88]
        memory = DiskReadMemory(stream, trace_addresses=[0x4024])
        program = [
            0xA9, 0x00,
            0x20,
            self.labels["WriteFile"] & 0xFF,
            self.labels["WriteFile"] >> 8,
            0x00,
            0x04,
            0x20,
            0x04,
            0x4C, 0x00, 0x91,
        ]
        new_header = [0x08] + [0x00] * 8 + [0x00, 0x60, 0x01, 0x00, 0x00, 0x00, 0x60, 0x00]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x0400:0x040A] = disk_id
            memory[0x0420:0x0420 + len(new_header)] = new_header
            memory[0x6000] = 0x5A
            memory[0x00FA] = 0x2E
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80

        mpu, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup, max_steps=80000)

        self.assertEqual(mpu.a, 0x00)
        current_ctrl = None
        saw_write = False
        for address, value in memory.writes:
            if address == 0x4025:
                current_ctrl = value
            elif address == 0x4024:
                saw_write = True
                self.assertIsNotNone(current_ctrl)
                self.assertNotEqual(current_ctrl & 0x40, 0x00)
        self.assertTrue(saw_write)

    def test_xfer_byte_polls_nesdev_and_legacy_emulator_transfer_flags(self):
        source = (SRC / "diskio_private.asm").read_text()
        section = source.split("XferByteImpl:", 1)[1].split("ReadKeyboardImpl:", 1)[0]
        masks = re.findall(r"LDA\s+#%([01]{8})\s+BIT\s+DISKSTATUS", section)
        self.assertEqual(masks, ["10000010", "10000010"])

    def test_xfer_byte_read_accepts_nesdev_byte_transfer_flag(self):
        def setup(_, memory):
            memory[0x00FA] = 0x04
            memory[0x4030] = 0x80
            memory[0x4031] = 0xA5

        mpu, _ = run_subroutine(self.rom, self.labels["XferByte"], setup)
        self.assertEqual(mpu.a, 0xA5)

    def test_xfer_byte_read_accepts_legacy_transfer_compatibility_bit(self):
        def setup(_, memory):
            memory[0x00FA] = 0x04
            memory[0x4030] = 0x02
            memory[0x4031] = 0xA5

        mpu, _ = run_subroutine(self.rom, self.labels["XferByte"], setup)
        self.assertEqual(mpu.a, 0xA5)

    def test_xfer_byte_masks_interrupts_while_polling_read(self):
        memory = InterruptGuardDiskReadMemory([0x5A])

        def setup(mpu, memory):
            mpu.p &= ~0x04
            memory[0x00FA] = 0x04

        mpu, memory = run_subroutine_with_memory(self.rom, self.labels["XferByte"], memory, setup)
        self.assertEqual(mpu.a, 0x5A)
        self.assertEqual(mpu.p & 0x04, 0x00)
        self.assertTrue(memory.transfer_status_read_i_flags)
        self.assertTrue(all(memory.transfer_status_read_i_flags))

    def test_xfer_byte_read_returns_eof_when_drive_becomes_unready(self):
        memory = StalledDiskTransferMemory(drive_status=0x02)

        def setup(mpu, memory):
            mpu.p &= ~0x04
            memory[0x00FA] = 0x04

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["XferByte"],
            memory,
            setup,
            max_steps=200,
        )
        self.assertEqual(mpu.a, 0x28)
        self.assertEqual(mpu.p & 0x04, 0x00)
        self.assertGreater(memory.drive_status_reads, 0)
        self.assertEqual(memory.read_data_reads, 0)

    def test_check_block_type_returns_eof_when_drive_becomes_unready(self):
        memory = StalledDiskTransferMemory(drive_status=0x02)

        def setup(mpu, memory):
            memory[0x00FA] = 0x04
            mpu.a = 0x01

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["CheckBlockType"],
            memory,
            setup,
            max_steps=300,
        )
        self.assertEqual(mpu.a, 0x28)
        self.assertGreater(memory.drive_status_reads, 0)

    def test_check_block_type_returns_disk_missing_from_xfer_byte(self):
        memory = StalledDiskTransferMemory(drive_status=0x01)

        def setup(mpu, memory):
            memory[0x00FA] = 0x04
            mpu.a = 0x01

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["CheckBlockType"],
            memory,
            setup,
            max_steps=300,
        )
        self.assertEqual(mpu.a, 0x01)
        self.assertGreater(memory.drive_status_reads, 0)

    def test_write_block_type_returns_disk_missing_from_xfer_byte(self):
        memory = StalledDiskTransferMemory(drive_status=0x01)

        def setup(mpu, memory):
            mpu.p &= ~0x04
            memory[0x00FA] = 0x00
            mpu.a = 0x02

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["WriteBlockType"],
            memory,
            setup,
            max_steps=300,
        )
        self.assertEqual(mpu.a, 0x01)
        self.assertEqual(mpu.p & 0x04, 0x00)
        self.assertGreater(memory.drive_status_reads, 0)

    def test_check_disk_header_reports_eof_inside_signature(self):
        signature_prefix = [0x2A, 0x4E, 0x49]
        memory = EndOfHeadAfterStreamDiskReadMemory([0x01] + signature_prefix)

        def setup(_, memory):
            memory[0x00FA] = 0x04
            memory[0x0000] = 0x00
            memory[0x0001] = 0x04

        mpu, _ = run_subroutine_with_memory(
            self.rom,
            self.labels["CheckDiskHeader"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x28)

    def test_check_disk_header_reports_eof_inside_disk_id(self):
        signature = [0x2A, 0x4E, 0x49, 0x4E, 0x54, 0x45, 0x4E, 0x44, 0x4F, 0x2D, 0x48, 0x56, 0x43, 0x2A]
        memory = EndOfHeadAfterStreamDiskReadMemory([0x01] + signature)

        def setup(_, memory):
            memory[0x00FA] = 0x04
            memory[0x0000] = 0x00
            memory[0x0001] = 0x04
            memory[0x0400:0x040A] = [0x01, 0x54, 0x53, 0x54, 0x20, 0x00, 0x01, 0x00, 0x00, 0x00]

        mpu, _ = run_subroutine_with_memory(
            self.rom,
            self.labels["CheckDiskHeader"],
            memory,
            setup,
        )
        self.assertEqual(mpu.a, 0x28)

    def test_low_level_read_keeps_cpu_irqs_masked_until_block_end(self):
        memory = DiskReadMemory([0x01, 0x91, 0x88], trace_addresses=[0x4025])
        program = [
            0x58,                    # CLI
            0xA9, 0x01,              # LDA #$01
            0x20,
            self.labels["CheckBlockType"] & 0xFF,
            self.labels["CheckBlockType"] >> 8,
            0x08,                    # PHP
            0x68,                    # PLA
            0x8D, 0x00, 0x03,        # STA $0300
            0x20,
            self.labels["EndOfBlockRead"] & 0xFF,
            self.labels["EndOfBlockRead"] >> 8,
            0x8D, 0x02, 0x03,        # STA $0302
            0x08,                    # PHP
            0x68,                    # PLA
            0x8D, 0x01, 0x03,        # STA $0301
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2D

        _, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)

        self.assertNotEqual(memory[0x0300] & 0x04, 0x00)
        self.assertEqual(memory[0x0301] & 0x04, 0x00)
        self.assertEqual(memory[0x0302], 0x00)
        transfer_writes = [
            value for address, value in memory.writes
            if address == 0x4025 and value & 0x01
        ]
        self.assertTrue(transfer_writes)
        self.assertTrue(any(value & 0x80 for value in transfer_writes))

    def test_low_level_read_does_not_use_stack_page_as_fixed_scratch(self):
        memory = DiskReadMemory([0x01, 0x91, 0x88])
        program = [
            0xA9, 0x01,
            0x20,
            self.labels["CheckBlockType"] & 0xFF,
            self.labels["CheckBlockType"] >> 8,
            0x20,
            self.labels["EndOfBlockRead"] & 0xFF,
            self.labels["EndOfBlockRead"] >> 8,
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2D
            memory[0x0104] = 0xA5

        _, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)

        self.assertEqual(memory[0x0104], 0xA5)

    def test_check_block_type_restores_cpu_irq_state_on_error(self):
        memory = DiskReadMemory([0x00, 0x80, 0x01], trace_addresses=[0x4025])
        program = [
            0x58,                    # CLI
            0xA9, 0x02,              # LDA #$02
            0x20,
            self.labels["CheckBlockType"] & 0xFF,
            self.labels["CheckBlockType"] >> 8,
            0x8D, 0x00, 0x03,        # STA $0300
            0x08,                    # PHP
            0x68,                    # PLA
            0x8D, 0x01, 0x03,        # STA $0301
            0x4C, 0x00, 0x91,
        ]

        def setup(_, memory):
            memory[0x9000:0x9000 + len(program)] = program
            memory[0x00FA] = 0x2D

        _, memory = run_program_with_memory(self.rom, 0x9000, 0x9100, memory, setup)

        self.assertEqual(memory[0x0300], 0x23)
        self.assertEqual(memory[0x0301] & 0x04, 0x00)

    def test_xfer_byte_write_accepts_nesdev_byte_transfer_flag(self):
        def setup(mpu, memory):
            memory[0x00FA] = 0x00
            memory[0x4030] = 0x80
            mpu.a = 0x5A

        _, memory = run_subroutine(self.rom, self.labels["XferByte"], setup)
        self.assertEqual(memory[0x4024], 0x5A)

    def test_xfer_byte_write_accepts_legacy_transfer_compatibility_bit(self):
        def setup(mpu, memory):
            memory[0x00FA] = 0x00
            memory[0x4030] = 0x02
            mpu.a = 0x5A

        _, memory = run_subroutine(self.rom, self.labels["XferByte"], setup)
        self.assertEqual(memory[0x4024], 0x5A)

    def test_xfer_byte_write_returns_disk_full_when_drive_becomes_unready(self):
        memory = StalledDiskTransferMemory(drive_status=0x02)

        def setup(mpu, memory):
            mpu.p &= ~0x04
            memory[0x00FA] = 0x00
            mpu.a = 0x5A

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["XferByte"],
            memory,
            setup,
            max_steps=200,
        )
        self.assertEqual(mpu.a, 0x30)
        self.assertEqual(mpu.p & 0x04, 0x00)
        self.assertGreater(memory.drive_status_reads, 0)
        self.assertNotIn((0x4024, 0x5A), memory.writes)

    def test_end_of_block_write_does_not_require_transfer_flag_for_crc_output(self):
        memory = StalledDiskTransferMemory(drive_status=0x02)

        def setup(_, memory):
            memory[0x00FA] = 0x00

        mpu, memory = run_subroutine_with_memory(
            self.rom,
            self.labels["EndOfBlkWrite"],
            memory,
            setup,
            max_steps=300,
        )
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory.writes[-1], (0x4025, 0x00))
        self.assertNotIn((0x4024, 0x00), memory.writes)
        self.assertEqual(memory.drive_status_reads, 0)

    def test_get_hardcoded_pointers_fetches_one_pointer(self):
        def setup(mpu, memory):
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x8000:0x8006] = [
                0x20, 0x00, 0x90,  # JSR $9000
                0x34, 0x12,        # direct pointer
                0xEA,              # sentinel
            ]
            memory[0x9000:0x9006] = [
                0xA9, 0x55,        # LDA #$55
                0x20, 0xE7, 0xE3,  # JSR GetHardCodedPointers
                0x60,              # RTS
            ]

        mpu, memory = run_program(self.rom, 0x8000, 0x8005, setup)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x0000], 0x34)
        self.assertEqual(memory[0x0001], 0x12)
        self.assertEqual(memory[0x0002], 0x55)

    def test_get_hardcoded_pointers_fetches_two_pointers(self):
        def setup(mpu, memory):
            memory[0x4032] = 0x00
            memory[0x4033] = 0x80
            memory[0x8000:0x8008] = [
                0x20, 0x00, 0x90,  # JSR $9000
                0x34, 0x12,
                0x78, 0x56,
                0xEA,              # sentinel
            ]
            memory[0x9000:0x9006] = [
                0xA9, 0xFF,        # LDA #$FF
                0x20, 0xE7, 0xE3,  # JSR GetHardCodedPointers
                0x60,              # RTS
            ]

        mpu, memory = run_program(self.rom, 0x8000, 0x8007, setup)
        self.assertEqual(mpu.a, 0x00)
        self.assertEqual(memory[0x0000:0x0004], [0x34, 0x12, 0x78, 0x56])

    def test_fetch_two_direct_pointers_fetches_both_and_skips_inline_data(self):
        def setup(_, memory):
            memory[0x8000:0x8008] = [
                0x20, 0x00, 0x90,  # JSR $9000
                0x34, 0x12,
                0x78, 0x56,
                0xEA,              # sentinel
            ]
            memory[0x9000:0x9004] = [
                0x20,
                self.labels["FetchTwoDirectPointers"] & 0xFF,
                self.labels["FetchTwoDirectPointers"] >> 8,
                0x60,
            ]

        _, memory = run_program(self.rom, 0x8000, 0x8007, setup)
        self.assertEqual(memory[0x000A], 0x34)
        self.assertEqual(memory[0x000B], 0x12)
        self.assertEqual(memory[0x0002], 0x78)
        self.assertEqual(memory[0x0003], 0x56)

    def test_get_hardcoded_pointers_write_protect_returns_to_outer_caller(self):
        def setup(mpu, memory):
            memory[0x4032] = 0x04
            memory[0x4033] = 0x80
            memory[0x8000:0x8006] = [
                0x20, 0x00, 0x90,  # JSR $9000
                0x34, 0x12,
                0xEA,              # sentinel
            ]
            memory[0x9000:0x9008] = [
                0xA9, 0x00,        # LDA #$00
                0x20, 0xEA, 0xE3,  # JSR GetHardCodedPointersWriteProtected
                0xA9, 0x99,        # should be skipped on error
                0x60,
            ]

        mpu, _ = run_program(self.rom, 0x8000, 0x8005, setup)
        self.assertEqual(mpu.a, 0x03)

    def test_upload_object_uses_direct_tile_arrangement(self):
        def setup(mpu, memory):
            memory[0x0000] = 0x00
            memory[0x0001] = 0x04
            memory[0x0400:0x040C] = [
                0x00,  # render
                0x20,  # y
                0x00,  # fractional y
                0x30,  # x
                0x00,  # fractional x
                0x01,  # animation frame
                0x00,
                0x10,  # direct tile id, big endian pointer value $0010
                0x00,  # no flips
                0x02,  # palette
                0x22,  # 2 high by 2 wide
                0x00,  # OAM byte offset
            ]

        _, memory = run_subroutine(self.rom, self.labels["UploadObject"], setup)
        self.assertEqual(memory[0x0200:0x0210], [
            0x20, 0x14, 0x02, 0x30,
            0x28, 0x15, 0x02, 0x30,
            0x20, 0x16, 0x02, 0x38,
            0x28, 0x17, 0x02, 0x38,
        ])


if __name__ == "__main__":
    unittest.main()
