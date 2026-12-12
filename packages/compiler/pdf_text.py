"""PDF sayfa metnini ayrı ve süre sınırlı bir süreçte çıkarır."""

import io
import json
import logging
import sys

from pypdf import PdfReader, apply_configuration


MAX_BYTES = 8 * 1024 * 1024


def extract(data):
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-"):
        raise ValueError("PDF_FORMAT_INVALID")
    limit = 2 * 1024 * 1024
    options = {
        "maximum_declared_stream_length": limit,
        "array_based_stream_maximum_output_length": limit,
        "zlib_maximum_output_length": limit,
        "lzw_maximum_output_length": limit,
        "run_length_maximum_output_length": limit,
        "brotli_maximum_output_length": limit,
        "image_maximum_buffer_size": limit,
        "stream_decoding_work_maximum_length": 4 * limit,
        "stream_parsing_work_maximum_count": 100_000,
        "page_tree_maximum_entries": 2000,
        "page_tree_maximum_depth": 24,
        "page_tree_maximum_page_entries": 201,
        "xform_maximum_invocations_per_extraction": 100,
        "jbig2dec_binary": None,
    }
    with apply_configuration(**options):
        reader = PdfReader(io.BytesIO(data), strict=True, root_object_recovery_limit=1000,
                           xref_stream_maximum_entries=20000, xref_rebuild_maximum_entries=20000)
        try:
            if reader.is_encrypted or len(reader.pages) > 200:
                raise ValueError("PDF_RESOURCE_OR_ENCRYPTION_LIMIT")
            output, size = [], 0
            for index, page in enumerate(reader.pages, 1):
                text = page.extract_text().strip()
                encoded = text.encode()
                size += len(encoded)
                if len(encoded) > 128 * 1024 or size > limit:
                    raise ValueError("PDF_TEXT_LIMIT")
                if text:
                    output.append((index, text))
            return output
        finally:
            reader.close()


def main():
    logging.disable(logging.CRITICAL)
    try:
        result = extract(sys.stdin.buffer.read(MAX_BYTES + 1))
    except Exception:
        return 1
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
