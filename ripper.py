# ------------------------------------------------------------------------
# USAGE
# ------------------------------------------------------------------------
# Open a termial in the script file's location, then run one of the
# following commands:
#     [>]: python <script name with extension> <path to rom file>
#     [>]: py -m <script name without extension> <path to rom file>


# ------------------------------------------------------------------------
# START OF USER CONFIG
# ------------------------------------------------------------------------

# When set to "True", the script will extract vanilla soundfonts alongside
# any modified soundfonts. When set to "False", the script will only extract
# modified soundfonts.
EXTRACT_VANILLA_SOUNDFONTS: bool = True

# ------------------------------------------------------------------------
# END OF USER CONFIG
# ------------------------------------------------------------------------


# NOTE: Do not edit code below unless you know what you are doing!


# ------------------------------------------------------------------------
# IMPORTS
# ------------------------------------------------------------------------
from array import array
from dataclasses import dataclass
from enum import Enum, IntEnum, StrEnum
from functools import cached_property
import hashlib
from pathlib import Path
import struct
import sys
from time import strftime
from typing import Callable, Final


# ------------------------------------------------------------------------
# CONSTANTS
# ------------------------------------------------------------------------
#region Constants
LAST_UPDATED: Final[str] = '2026.04.29'

SCRIPT_DIR: Final[Path] = Path(__file__).resolve().parents[0]
ROM_FILE: Final[Path] = Path(sys.argv[1]).resolve()

COMPRESSED_LEN: Final[int] = 33_554_432 # 32 * 1024 * 1024
DECOMPRESSED_LEN: Final[int] = 67_108_864 # 64 * 1024 * 1024

HEADER_UNIQUE_CODE: Final[int] = 0x3C
HEADER_COUNTRY_CODE: Final[int] = 0x3E
HEADER_ROM_VERSION: Final[int] = 0x3F
#endregion Constants


# ------------------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------------------
#region Helpers
def swap_words(buffer: bytearray):
    ''' Swaps all words in the given buffer (in-place). '''
    if len(buffer) % 4 != 0:
        raise ValueError(f'Invalid buffer length for word operations')

    arr = array('I', buffer); arr.byteswap()
    buffer[:] = arr.tobytes()


def swap_halfwords(buffer: bytearray):
    ''' Swaps all halfwords in the given buffer (in-place). '''
    if len(buffer) % 2 != 0:
        raise ValueError(f'Invalid buffer length for halfword operations')

    arr = array('H', buffer); arr.byteswap()
    buffer[:] = arr.tobytes()


def swap_doublewords(buffer: bytearray):
    ''' Swaps all doublewords in the given buffer (in-place). '''
    if len(buffer) % 8 != 0:
        raise ValueError(f'Invalid buffer length for doubleword operations')

    arr = array('Q', buffer); arr.byteswap()
    buffer[:] = arr.tobytes()
#endregion Helpers


# ------------------------------------------------------------------------
# ENUMERATIONS
# ------------------------------------------------------------------------
#region Enums
# ANSI COLORS: https://talyian.github.io/ansicolors/
class ANSI(StrEnum):
    RESET = '\x1b[0m'
    GREY_038_005_008 = '\x1b[38;5;8m'
    GREEN_038_005_115 = '\x1b[38;5;115m'
    YELLOW_033 = '\x1b[33m'
    BLUE_038_005_014 = '\x1b[38;5;14m'
    BLUE_038_005_039 = '\x1b[38;5;39m' # Ocarina of Time
    PINK_038_005_021 = '\x1b[38;5;218m'
    PURPLE_038_005_141 = '\x1b[38;5;141m' # Majora's Mask


class Endian(IntEnum):
    ''' Binary data byte order. '''
    BIG = 0
    LITTLE = 1
    BYTESWAPPED_BIG = 2
    BYTESWAPPED_LITTLE = 3


class Game(Enum):
    ''' Game a Nintendo 64 ROM's unique code belongs to. '''
    OCARINA_OF_TIME = 'ZL'
    MAJORAS_MASK = 'ZS'


class Version(Enum):
    ''' Region and version of Nintendo 64 ROMs. '''
    NTSC_J_0 = 'ntsc_j_0'
    NTSC_J_1 = 'ntsc_j_1'
    NTSC_J_2 = 'ntsc_j_2'
    NTSC_U_0 = 'ntsc_u_0'
    NTSC_U_1 = 'ntsc_u_1'
    NTSC_U_2 = 'ntsc_u_2'
    PAL_0 = 'pal_0'
    PAL_1 = 'pal_1'


class CountryCode(Enum):
    ''' Nintendo 64 country codes. '''
    ALL = 'A'
    BRAZIL = 'B'
    CHINA = 'C'
    GERMANY = 'D'
    NORTH_AMERICA = 'E'
    FRANCE = 'F'
    GATEWAY_64_NTSC = 'G'
    NETHERLANDS = 'H'
    ITALY = 'I'
    JAPAN = 'J'
    KOREA = 'K'
    GATEWAY_64_PAL = 'L'
    CANADA = 'N'
    EUROPE_P = 'P'
    SPAIN = 'S'
    AUSTRALIA = 'U'
    SCANDINAVIA = 'W'
    EUROPE_X = 'X'
    EUROPE_Y = 'Y'
    EUROPE_Z = 'Z'
#endregion Enums


# ------------------------------------------------------------------------
# DATACLASSES
# ------------------------------------------------------------------------
#region Dataclasses
@dataclass
class AudioItem:
    address: int
    length: int
#endregion Dataclasses


# ------------------------------------------------------------------------
# BYTE ORDER
# ------------------------------------------------------------------------
#region Byte Order
# Nintendo 64 ROMs can have four byte ordering patterns:
# 1. Big Endian - 32-bit words store their MSB at the lowest possible memory address.
# 2. Little Endian - 32-bit words store their LSB at the lowest possible memory address.
# 3. Byteswapped Big - Big endian but 16-bit words have their bytes swapped.
# 4. Byteswapped Little - Little endian but 16-bit words have their bytes swapped.
#
BIG_ENDIAN_MAGIC_WORD: Final[bytes] = b'\x80\x37\x12\x40'
LITTLE_ENDIAN_MAGIC_WORD: Final[bytes] = b'\x40\x12\x37\x80'
BYTESWAPPED_BIG_MAGIC_WORD: Final[bytes] = b'\x37\x80\x40\x12'
BYTESWAPPED_LITTLE_MAGIC_WORD: Final[bytes] = b'\x12\x40\x80\x37'

MAGIC_TO_ENDIAN: dict[bytes, Endian] = {
    BIG_ENDIAN_MAGIC_WORD: Endian.BIG,
    LITTLE_ENDIAN_MAGIC_WORD: Endian.LITTLE,
    BYTESWAPPED_BIG_MAGIC_WORD: Endian.BYTESWAPPED_BIG,
    BYTESWAPPED_LITTLE_MAGIC_WORD: Endian.BYTESWAPPED_LITTLE,
}

ENDIAN_TO_MAGIC: dict[Endian, bytes] = {
    Endian.BIG: BIG_ENDIAN_MAGIC_WORD,
    Endian.LITTLE: LITTLE_ENDIAN_MAGIC_WORD,
    Endian.BYTESWAPPED_BIG: BYTESWAPPED_BIG_MAGIC_WORD,
    Endian.BYTESWAPPED_LITTLE: BYTESWAPPED_LITTLE_MAGIC_WORD,
}

TO_BIG_ENDIAN: dict[Endian, tuple[Callable, ...]] = {
    Endian.BIG: (),
    Endian.LITTLE: (swap_words,),
    Endian.BYTESWAPPED_BIG: (swap_halfwords,),
    Endian.BYTESWAPPED_LITTLE: (swap_words, swap_halfwords,),
}


def detect_byte_order(buffer: bytes | bytearray | memoryview) -> Endian:
    ''' Detects the byte order of a Nintendo 64 ROM using the first 4-bytes of the ROM's buffer. '''
    # The first 32-bit word of the Nintedo 64 ROM is a leading byte followed
    # by the PI BSD DOM1 configuration. For all known Nintndo 64 commercial
    # games, these four bytes are constant. Because of this, the byte order
    # of the ROM can be determined by reading just those four bytes. The DOM
    # configuration determines the speed at which data can be accessed from
    # the ROM, so third-parties could modify this data. This makes the check
    # fragile unless you use an unmodified ROM. However, this check is fast,
    # simple, and mostly constant, so it is best to just follow convention.
    #
    # source: https://n64brew.dev/wiki/ROM_Header
    #
    magic_word: bytes | bytearray | memoryview = buffer[:4]

    try:
        return MAGIC_TO_ENDIAN[magic_word]
    except KeyError:
        raise ValueError(f'Unknown ROM magic word: 0x{magic_word:0X}')


def convert_byte_order(buffer: bytes | bytearray | memoryview, *, from_: Endian, to: Endian) -> memoryview:
    ''' Converts a Nintendo 64 ROM's buffer to the specified byte order. '''
    if from_ == to:
        return memoryview(buffer)

    # Data is moved to a bytearray because swapping functions
    # perform operations in-place instead of making a new copy
    # of the data, then performing their operations.
    #
    data = bytearray(buffer)

    def swap_words(data: bytearray, operations: tuple[Callable, ...]):
        for op in operations:
            op(data)

    # Double swapping should be inexpensive since swap methods
    # should use array and the size of the data converts in less
    # than a second.
    #
    swap_words(data, TO_BIG_ENDIAN[from_])
    assert data[:4] == BIG_ENDIAN_MAGIC_WORD

    swap_words(data, TO_BIG_ENDIAN[to])
    assert data[:4] == ENDIAN_TO_MAGIC[to]

    return memoryview(data)
#endregion Byte Order


# ------------------------------------------------------------------------
# HASHES
# ------------------------------------------------------------------------
#region Hashes
OOT_NTSC_0_SOUNDFONT_HASHES: Final[list[str]] = [
    'ea26ffbb65a3818cbdf165c7ccc35942', # Soundfont 0x00
    '27c750baa420a50c72c8b7a8f8633506', # Soundfont 0x01
    '1b4f87a0fbda7af83e4a3bc854a80573', # Soundfont 0x02
    'f851db888420a85e2a5cd4b1415acd1e', # Soundfont 0x03
    '3668d11b33326c053704cc9778dad5ed', # Soundfont 0x04
    '1575eff7c671932ba32b81e8ea83045b', # Soundfont 0x05
    'adb09c6c7190b8e24d5e9918cff2443d', # Soundfont 0x06
    'bcb91f7d297653ee0adc624094bbf054', # Soundfont 0x07
    'a5dbd76e14c7aed6c5a16ff9d798689f', # Soundfont 0x08
    'df33da8bf44027c4b4b0cc619794bee5', # Soundfont 0x09
    '399e1f09c193bb8d62b8a322b75ae4c2', # Soundfont 0x0A
    '8e824dc87b1e76bd93f2d1eb339a7bd0', # Soundfont 0x0B
    '8388fe6a7e1c1e99537de819be9c057f', # Soundfont 0x0C
    '55d460d57c540b5aacdd576c2db9415c', # Soundfont 0x0D
    '20a9c8d491c011c3b0cd0fc83c695b7c', # Soundfont 0x0E
    '76094e664276a8107ef8af4f3b776659', # Soundfont 0x0F
    '94c4cde689b23785ac5270570d6ea9a8', # Soundfont 0x10
    '2256e64605a9da6235f027cd73234454', # Soundfont 0x11
    'ecab64d615dfe0536173821d6d06d334', # Soundfont 0x12
    '02f3a7da86f596b6a7829a654c96c9f8', # Soundfont 0x13
    'c5e17760352eb0b17ad1038aded0a9cc', # Soundfont 0x14
    'b4c9c45c7d885853d7b1f75ebe710700', # Soundfont 0x15
    '132f627aa099ba28fd291c5375355a9e', # Soundfont 0x16
    'c9d8ce5734fec3067f9ed4b01741ac21', # Soundfont 0x17
    '690475802d41b874a0b3e2328a15db2b', # Soundfont 0x18
    'a37388a7414fc2ac05691be72c753366', # Soundfont 0x19
    'c186460d9696cddf2cbb7890bc2ea1d6', # Soundfont 0x1A
    '1f31b10ce531d7418f8a94ff96d8b726', # Soundfont 0x1B
    'aaddf95223fe146c964361f2014b9e82', # Soundfont 0x1C
    '9538afb957aef62c2ee2792d049938d0', # Soundfont 0x1D
    '1dc89d70db5d84ddbe728e37e0c6cca3', # Soundfont 0x1E
    '9824d2d9488f07273fc9693498c2f029', # Soundfont 0x1F
    'e545641c535b5a7c235c523a67e6959c', # Soundfont 0x20
    '786c42dd0894d1b7ce0479a6cafc523d', # Soundfont 0x21
    '1674626eca372e60e241cab1125364b7', # Soundfont 0x22
    '63d8832b2467bae8d1545f6fe01f7957', # Soundfont 0x23
    '116bf84ebb6d0a6037a582a460b24553', # Soundfont 0x24
    '280fdb4d6dd3fdcddf27d0b8721eca4a', # Soundfont 0x25
]

MM_NTSC_U_0_SOUNDFONT_HASHES: Final[list[str]] = [
    'cba1e9ddd1e534595c8c7c963b640f44', # Soundfont 0x00
    'b357bed90b5a83eaccd8d52e23cfd355', # Soundfont 0x01
    'f65ba401cca7a53e84270542f6077b81', # Soundfont 0x02
    '92e4fe285db4d830a30ac4aeb9984327', # Soundfont 0x03
    'b698272996665d97d1b43035f8e290e5', # Soundfont 0x04
    '8c08b4d310ad9a6802c9396dd7cdcb64', # Soundfont 0x05
    '3fb35d82d9b20d2b2626cd33aeffa1f3', # Soundfont 0x06
    'fcc1be3116de0c6e276b39e35ee1caeb', # Soundfont 0x07
    '9fa6dab6e88faf5bda16a5b6fdd33bc6', # Soundfont 0x08
    '27ded428c42c7fbb5156911ed9af5f6f', # Soundfont 0x09
    'b4e63ee053fd87b9f25aea0cdeb25c52', # Soundfont 0x0A
    'bd70db424cb21fa44da7c7b323fff4cf', # Soundfont 0x0B
    'c57117ee5a97edfb145be9ef772e0060', # Soundfont 0x0C
    '836ed904273ea371ae7939cdd937de6c', # Soundfont 0x0D
    '7a2b6503b99a4eac0154d407be18e347', # Soundfont 0x0E
    '105c378def5d03771828ddaaedba2ae4', # Soundfont 0x0F
    '4d5874949f91f0590168d0308da47b26', # Soundfont 0x10
    'a33693602be931390b1773bb957536b9', # Soundfont 0x11
    '290aec96de1815b55eda232b08671c8e', # Soundfont 0x12
    'c4f49aec1049d41289be885a942e5b12', # Soundfont 0x13
    'def6040811d4c1debdae7223f47f94c1', # Soundfont 0x14
    '153b8aa382277c1db2c1901794c8061e', # Soundfont 0x15
    'e1e0734b8f438446867ac3f314b2def7', # Soundfont 0x16
    '8f0d839bd5a1308b00727afb14b61796', # Soundfont 0x17
    '80cbfe712340827fc608a30e78dba56b', # Soundfont 0x18
    '34f4f2af94f0dc2e18a49e00562a7f5f', # Soundfont 0x19
    '19e6872375cab8fde05e0e5f856c06bf', # Soundfont 0x1A
    'b270541c72dc8bc015dbe1b4f604c847', # Soundfont 0x1B
    '56938686da4b06b841156dc1152f7622', # Soundfont 0x1C
    '5a88b122e9ba2af2560404994ab6a5d2', # Soundfont 0x1D
    '667d1c8ee3244ff3fe925c3a51458cc4', # Soundfont 0x1E
    '3705c27811d20546adabaa315dede49c', # Soundfont 0x1F
    'a2d3dd0151d4245971cbf158a14301ab', # Soundfont 0x20
    'a8ef8c0fa5916ef02ee015851aaa92cc', # Soundfont 0x21
    '931f2fb8e280d4969647a05f548efb98', # Soundfont 0x22
    '3576c9db7909d44c0f0a2d5d1c73e0c0', # Soundfont 0x23
    'c2cd703125fa3115283d5803a0f68da5', # Soundfont 0x24
    'a83178ff6ac2c435a64b4af807876d75', # Soundfont 0x25
    'aa1c72ea68946acdda54c53e553caaf4', # Soundfont 0x26
    '3705c27811d20546adabaa315dede49c', # Soundfont 0x27
    '0ed45d14a9efaac20999668015dc503a', # Soundfont 0x28
]
#endregion Hashes


# ------------------------------------------------------------------------
# MAPPINGS
# ------------------------------------------------------------------------
#region Mappings
VERSION_MAP: Final[dict[tuple[CountryCode, int], Version]] = {
    # NTSC-J
    (CountryCode.JAPAN, 0): Version.NTSC_J_0,
    (CountryCode.JAPAN, 1): Version.NTSC_J_1,
    (CountryCode.JAPAN, 2): Version.NTSC_J_2,

    # NTSC-U
    (CountryCode.NORTH_AMERICA, 0): Version.NTSC_U_0,
    (CountryCode.NORTH_AMERICA, 1): Version.NTSC_U_1,
    (CountryCode.NORTH_AMERICA, 2): Version.NTSC_U_2,

    # PAL
    (CountryCode.EUROPE_P, 0): Version.PAL_0,
    (CountryCode.EUROPE_P, 1): Version.PAL_1,
}

ADDRESS_MAP: Final[str, dict[Game, AudioItem]] = {
    'AUDIOBANK': {
        Game.OCARINA_OF_TIME: AudioItem(address=0x0000D390, length=0x0001CA50),
        Game.MAJORAS_MASK: AudioItem(address=0x00020700, length=0x000263F0),
    },
    'AUDIOBANK_INDEX': {
        Game.OCARINA_OF_TIME: AudioItem(address=0x00B896A0, length=0x00000270),
        Game.MAJORAS_MASK: AudioItem(address=0x00C776C0, length=0x000002A0),
    },
}

SOUNDFONT_HASH_MAP: Final[dict[Game, list[str]]] = {
    Game.OCARINA_OF_TIME: OOT_NTSC_0_SOUNDFONT_HASHES,
    Game.MAJORAS_MASK: MM_NTSC_U_0_SOUNDFONT_HASHES,
}
#endregion Mappings


# ------------------------------------------------------------------------
# ROM
# ------------------------------------------------------------------------
#region ROM
class ROM:
    def __init__(self, file_path: Path):
        buffer: bytes = file_path.read_bytes()
        byte_order: Endian = detect_byte_order(buffer)

        self.view = convert_byte_order(buffer, from_=byte_order, to=Endian.BIG)

    @cached_property
    def game(self) -> Game:
        return Game(
            chr(self.view[HEADER_UNIQUE_CODE])
            + chr(self.view[HEADER_UNIQUE_CODE + 1])
        )

    @cached_property
    def version(self) -> Version:
        country = CountryCode(chr(self.view[HEADER_COUNTRY_CODE]))
        ver = self.view[HEADER_ROM_VERSION]
        return VERSION_MAP[country, ver]

    @cached_property
    def audiobank(self) -> bytes:
        if not self.is_valid():
            return b''

        item: AudioItem = ADDRESS_MAP['AUDIOBANK'][self.game]

        start = item.address
        end = start + item.length

        return self.view[start:end].tobytes()

    @cached_property
    def audiobank_index(self) -> bytes:
        if not self.is_valid():
            return b''

        item: AudioItem = ADDRESS_MAP['AUDIOBANK_INDEX'][self.game]

        start = item.address
        end = start + item.length

        return self.view[start:end].tobytes()

    def is_valid(self) -> bool:
        if len(self.view) != DECOMPRESSED_LEN:
            return False

        match self.game:
            case Game.OCARINA_OF_TIME:
                return self.version in {Version.NTSC_J_0, Version.NTSC_U_0}
            case Game.MAJORAS_MASK:
                return self.version == Version.NTSC_U_0
#endregion ROM


# ------------------------------------------------------------------------
# SYSTEM MESSAGES
# ------------------------------------------------------------------------
#region System Messages
class SystemMessage:
    @staticmethod
    def header():
        print(
            f'{ANSI.GREY_038_005_008}'
            + f'[▪]----------------------------------[▪]'
            + f'\n'
            + f' |    {ANSI.RESET}{ANSI.PINK_038_005_021}'
            + f'SOUNDFONT RIPPER'
            + f' {ANSI.GREY_038_005_008}v{LAST_UPDATED}    |'
            + f'\n'
            + f'[▪]----------------------------------[▪]'
            + f'{ANSI.RESET}'
        )

    @staticmethod
    def footer():
        print(
            f'{ANSI.GREY_038_005_008}'
            + f'[▪]----------------------------------[▪]'
            + f'\n'
            + f' |     {ANSI.RESET}{ANSI.GREEN_038_005_115}'
            + f'Process is now completed~'
            + f'      {ANSI.GREY_038_005_008}|'
            + f'\n'
            + f'[▪]----------------------------------[▪]'
            + f'{ANSI.RESET}'
            + f'\n'
        )
        input('Press ENTER to exit...')
        sys.exit(0)

    @staticmethod
    def detected_game(game: str, color: str):
        print(
            f'{ANSI.GREY_038_005_008}[{ANSI.PINK_038_005_021}>{ANSI.GREY_038_005_008}]: '
            + f'{ANSI.RESET}'
            + f'DETECTION: Detected game as {color}"{game}"'
            + f'{ANSI.RESET}'
        )

    @staticmethod
    def extracting_data():
        print(
            f'{ANSI.GREY_038_005_008}[{ANSI.PINK_038_005_021}>{ANSI.GREY_038_005_008}]: '
            + f'{ANSI.RESET}'
            + f'EXTRACTION: Writing ".zbank" and ".bankmeta" files...'
            + f'{ANSI.RESET}'
        )

    @staticmethod
    def successful_extraction(file_path: Path):
        print(
            f'{ANSI.GREY_038_005_008}[{ANSI.PINK_038_005_021}>{ANSI.GREY_038_005_008}]: '
            + f'{ANSI.RESET}'
            + f'EXTRACTION: Extracted files to {ANSI.YELLOW_033}"{str(file_path)}"'
            + f'{ANSI.RESET}'
        )

    @staticmethod
    def invalid_rom():
        print(
            f'{ANSI.GREY_038_005_008}[{ANSI.PINK_038_005_021}>{ANSI.GREY_038_005_008}]: '
            + f'{ANSI.RESET}'
            + f'ERROR: Unknown or unsupported ROM file!'
            + f'\n'
        )
        input('Press ENTER to exit...')
        sys.exit(1)
#endregion System Messages


def main():
    rom: ROM = ROM(ROM_FILE)

    if not rom.is_valid():
        SystemMessage.invalid_rom()

    SystemMessage.detected_game(
        game=rom.game.name,
        color=(
            ANSI.BLUE_038_005_039
            if rom.game == Game.OCARINA_OF_TIME
            else ANSI.PURPLE_038_005_141
        ),
    )

    soundfont_hashes: list[str] = SOUNDFONT_HASH_MAP[rom.game]
    table_entries: list[bytes] = [
        rom.audiobank_index[i:i+0x10]
        for i in range(0x10, len(rom.audiobank_index), 0x10)
    ]

    SystemMessage.extracting_data()
    output_dir: Path = Path(f'{rom.game.name}_{strftime('%Y-%m-%d_%H%M')}')

    for index, entry in enumerate(table_entries):
        address, length = struct.unpack('>II', entry[:0x8])

        if address <= 0 or length <= 0:
            continue

        data: bytes = rom.audiobank[address:address+length]
        hash: str = hashlib.md5(data).hexdigest()

        if (
            hash in soundfont_hashes and not EXTRACT_VANILLA_SOUNDFONTS
            or hash not in soundfont_hashes and EXTRACT_VANILLA_SOUNDFONTS
        ):
            continue

        if not output_dir.exists():
            output_dir.mkdir(parents=True, exist_ok=True)

        bankmeta: Path = output_dir / f'{index:0X}.bankmeta'
        zbank: Path = output_dir / f'{index:0X}.zbank'

        bankmeta.write_bytes(entry[0x08:0x10])
        zbank.write_bytes(data)

    SystemMessage.successful_extraction(output_dir)


if __name__ == '__main__':
    SystemMessage.header()
    main()
    SystemMessage.footer()