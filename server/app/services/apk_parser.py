import io
import struct
import zipfile
from pathlib import Path
from typing import Any, Union

RES_XML_TYPE = 0x0003
RES_STRING_POOL_TYPE = 0x0001
RES_XML_RESOURCE_MAP_TYPE = 0x0180
RES_XML_START_ELEMENT_TYPE = 0x0102

TYPE_STRING = 0x03
TYPE_FIRST_INT = 0x10
TYPE_LAST_INT = 0x1F

UTF8_FLAG = 0x00000100


def _read_utf8_len(data: bytes, pos: int) -> tuple[int, int]:
    first = data[pos]
    pos += 1
    if first & 0x80:
        second = data[pos]
        pos += 1
        return ((first & 0x7F) << 8) | second, pos
    return first, pos


def _read_utf16_len(data: bytes, pos: int) -> tuple[int, int]:
    first = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    if first & 0x8000:
        second = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        return ((first & 0x7FFF) << 16) | second, pos
    return first, pos


def _parse_string_pool(chunk: bytes) -> list[str]:
    if len(chunk) < 28:
        return []
    header_size = struct.unpack_from("<H", chunk, 2)[0]
    string_count, _style_count, flags, strings_start, _styles_start = struct.unpack_from(
        "<5I", chunk, 8
    )
    is_utf8 = bool(flags & UTF8_FLAG)

    offsets_start = header_size
    offsets_end = offsets_start + string_count * 4
    if offsets_end > len(chunk):
        return []
    offsets = struct.unpack_from(f"<{string_count}I", chunk, offsets_start)

    strings: list[str] = []
    for rel_off in offsets:
        pos = strings_start + rel_off
        if pos >= len(chunk):
            strings.append("")
            continue
        try:
            if is_utf8:
                _char_len, pos = _read_utf8_len(chunk, pos)
                byte_len, pos = _read_utf8_len(chunk, pos)
                raw = chunk[pos : pos + byte_len]
                strings.append(raw.decode("utf-8", errors="replace"))
            else:
                char_len, pos = _read_utf16_len(chunk, pos)
                raw = chunk[pos : pos + char_len * 2]
                strings.append(raw.decode("utf-16le", errors="replace"))
        except Exception:
            strings.append("")
    return strings


def parse_axml_manifest(axml_bytes: bytes) -> dict[str, Any]:
    """Parse binary AndroidManifest.xml (AXML) to extract package, versionName, versionCode."""
    result: dict[str, Any] = {
        "package_name": "",
        "version_name": "",
        "version_code": None,
    }
    if len(axml_bytes) < 8:
        return result

    root_type, root_header_size, _root_size = struct.unpack_from("<HHI", axml_bytes, 0)
    if root_type != RES_XML_TYPE:
        return result

    strings: list[str] = []
    pos = root_header_size
    total_len = len(axml_bytes)

    while pos + 8 <= total_len:
        chunk_type, chunk_header_size, chunk_size = struct.unpack_from("<HHI", axml_bytes, pos)
        if chunk_size < 8 or pos + chunk_size > total_len:
            break

        chunk = axml_bytes[pos : pos + chunk_size]
        if chunk_type == RES_STRING_POOL_TYPE:
            strings = _parse_string_pool(chunk)
        elif chunk_type == RES_XML_RESOURCE_MAP_TYPE:
            pass
        elif chunk_type == RES_XML_START_ELEMENT_TYPE and len(chunk) >= 36:
            # ResXMLTree_node header (16 bytes) + ResXMLTree_attrExt (20 bytes)
            _ns_idx, name_idx, attr_start, attr_size, attr_count = struct.unpack_from(
                "<iiHHH", chunk, 16
            )
            elem_name = strings[name_idx] if 0 <= name_idx < len(strings) else ""
            if elem_name == "manifest":
                attr_pos = 16 + attr_start
                for _ in range(attr_count):
                    if attr_pos + attr_size > len(chunk) or attr_size < 20:
                        break
                    _a_ns, a_name_idx, a_raw_idx, _val_size, _res0, val_type, val_data = (
                        struct.unpack_from("<iiiHBBi", chunk, attr_pos)
                    )
                    attr_name = (
                        strings[a_name_idx] if 0 <= a_name_idx < len(strings) else ""
                    )

                    if attr_name == "package":
                        if val_type == TYPE_STRING and 0 <= val_data < len(strings):
                            result["package_name"] = strings[val_data].strip()
                        elif 0 <= a_raw_idx < len(strings):
                            result["package_name"] = strings[a_raw_idx].strip()
                    elif attr_name == "versionName":
                        if val_type == TYPE_STRING and 0 <= val_data < len(strings):
                            result["version_name"] = strings[val_data].strip()
                        elif 0 <= a_raw_idx < len(strings):
                            result["version_name"] = strings[a_raw_idx].strip()
                        elif TYPE_FIRST_INT <= val_type <= TYPE_LAST_INT:
                            result["version_name"] = str(val_data)
                    elif attr_name == "versionCode":
                        if TYPE_FIRST_INT <= val_type <= TYPE_LAST_INT:
                            result["version_code"] = int(val_data)
                        elif 0 <= a_raw_idx < len(strings) and strings[a_raw_idx].isdigit():
                            result["version_code"] = int(strings[a_raw_idx])

                    attr_pos += attr_size
                return result

        pos += chunk_size

    return result


def parse_apk_metadata(apk_source: Union[Path, bytes]) -> dict[str, Any]:
    """Extract package_name, version_name, and version_code from an APK file or bytes."""
    default = {"package_name": "", "version_name": "", "version_code": None}
    try:
        zf_target: Any = (
            io.BytesIO(apk_source) if isinstance(apk_source, (bytes, bytearray)) else apk_source
        )
        with zipfile.ZipFile(zf_target, "r") as zf:
            if "AndroidManifest.xml" not in zf.namelist():
                return default
            manifest_bytes = zf.read("AndroidManifest.xml")
            return parse_axml_manifest(manifest_bytes)
    except Exception:
        return default
