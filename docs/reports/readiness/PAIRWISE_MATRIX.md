# Pairwise Conversion Matrix (H11-T01)

- Rows: 70 (greedy pairwise covering array)
- Status counts: {"blocked": 1, "failed": 43, "succeeded": 26}
- Corpus (synthetic, CC0-1.0) hash: `e44beb655e737b4133d905081b497c68a2f941fe8423cf7da2418035dea8c266`
- Pair coverage: route_x_variant=70/70, route_x_policy=70/70, variant_x_policy=25/25
- Problems: 0

| # | Route | Variant | Policy | Status | Adapter(s) | Error codes | Verified |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | png_to_bmp | normal | default | succeeded | pillow |  | True |
| 1 | png_to_bmp | empty | overwrite_error | failed | pillow | INVALID_INPUT | None |
| 2 | png_to_bmp | truncated | overwrite_overwrite | failed | pillow | CONVERSION_FAILED | None |
| 3 | png_to_bmp | misextension | overwrite_rename | succeeded | pillow |  | True |
| 4 | png_to_bmp | missing | no_allow_lossy | failed | pillow | INVALID_INPUT | None |
| 5 | png_to_jpg | normal | overwrite_error | failed | pillow | OUTPUT_EXISTS | None |
| 6 | png_to_jpg | empty | default | failed | pillow | INVALID_INPUT | None |
| 7 | png_to_jpg | truncated | overwrite_rename | failed | pillow | CONVERSION_FAILED | None |
| 8 | png_to_jpg | misextension | overwrite_overwrite | succeeded | pillow |  | True |
| 9 | wav_to_mp3 | normal | overwrite_overwrite | succeeded | ffmpeg |  | True |
| 10 | wav_to_mp3 | empty | overwrite_rename | failed | ffmpeg | INVALID_INPUT | None |
| 11 | wav_to_mp3 | truncated | default | succeeded | ffmpeg |  | True |
| 12 | wav_to_mp3 | misextension | overwrite_error | failed | ffmpeg | OUTPUT_EXISTS | None |
| 13 | srt_to_vtt | normal | overwrite_rename | succeeded | pysubs2 |  | True |
| 14 | srt_to_vtt | empty | overwrite_overwrite | failed | pysubs2 | INVALID_INPUT | None |
| 15 | srt_to_vtt | truncated | overwrite_error | failed | pysubs2 | OUTPUT_EXISTS | None |
| 16 | srt_to_vtt | misextension | default | succeeded | pysubs2 |  | True |
| 17 | srt_to_md | normal | no_allow_lossy | succeeded | pysubs2,docling |  | True |
| 18 | srt_to_md | missing | default | failed | pysubs2,docling | INVALID_INPUT | None |
| 19 | csv_to_json | empty | no_allow_lossy | failed | textdata | INVALID_INPUT | None |
| 20 | csv_to_json | missing | overwrite_error | failed | textdata | INVALID_INPUT | None |
| 21 | json_to_csv | truncated | no_allow_lossy | failed | textdata | INVALID_INPUT | None |
| 22 | json_to_csv | missing | overwrite_overwrite | failed | textdata | INVALID_INPUT | None |
| 23 | md_to_html | misextension | no_allow_lossy | failed | docling | CONVERSION_FAILED | None |
| 24 | md_to_html | missing | overwrite_rename | failed | docling | INVALID_INPUT | None |
| 25 | png_to_jpg | missing | no_allow_lossy | failed | pillow | INVALID_INPUT | None |
| 26 | wav_to_mp3 | missing | no_allow_lossy | failed | ffmpeg | INVALID_INPUT | None |
| 27 | srt_to_vtt | missing | no_allow_lossy | failed | pysubs2 | INVALID_INPUT | None |
| 28 | srt_to_md | empty | overwrite_error | failed | pysubs2,docling | INVALID_INPUT | None |
| 29 | srt_to_md | truncated | overwrite_overwrite | succeeded | pysubs2,docling |  | True |
| 30 | srt_to_md | misextension | overwrite_rename | succeeded | pysubs2,docling |  | True |
| 31 | csv_to_json | normal | default | succeeded | textdata |  | True |
| 32 | csv_to_json | truncated | overwrite_overwrite | succeeded | textdata |  | True |
| 33 | csv_to_json | misextension | overwrite_rename | blocked | textdata | UNSUPPORTED_FORMAT | None |
| 34 | json_to_csv | normal | default | succeeded | textdata |  | True |
| 35 | json_to_csv | empty | overwrite_error | failed | textdata | INVALID_INPUT | None |
| 36 | json_to_csv | misextension | overwrite_rename | succeeded | textdata |  | True |
| 37 | md_to_html | normal | default | succeeded | docling |  | True |
| 38 | md_to_html | empty | overwrite_error | failed | docling | INVALID_INPUT | None |
| 39 | md_to_html | truncated | overwrite_overwrite | succeeded | docling |  | True |
| 40 | docx_to_md | normal | default | succeeded | docling |  | True |
| 41 | docx_to_md | empty | overwrite_error | failed | docling | INVALID_INPUT | None |
| 42 | docx_to_md | truncated | overwrite_overwrite | failed | docling | CONVERSION_FAILED | None |
| 43 | docx_to_md | misextension | overwrite_rename | succeeded | docling |  | True |
| 44 | docx_to_md | missing | no_allow_lossy | failed | docling | INVALID_INPUT | None |
| 45 | xlsx_to_md | normal | default | succeeded | docling |  | True |
| 46 | xlsx_to_md | empty | overwrite_error | failed | docling | INVALID_INPUT | None |
| 47 | xlsx_to_md | truncated | overwrite_overwrite | failed | docling | CONVERSION_FAILED | None |
| 48 | xlsx_to_md | misextension | overwrite_rename | failed | docling | CONVERSION_FAILED | None |
| 49 | xlsx_to_md | missing | no_allow_lossy | failed | docling | INVALID_INPUT | None |
| 50 | pdf_to_md | normal | default | succeeded | docling |  | True |
| 51 | pdf_to_md | empty | overwrite_error | failed | docling | INVALID_INPUT | None |
| 52 | pdf_to_md | truncated | overwrite_overwrite | failed | docling | CONVERSION_FAILED | None |
| 53 | pdf_to_md | misextension | overwrite_rename | succeeded | docling |  | True |
| 54 | pdf_to_md | missing | no_allow_lossy | failed | docling | INVALID_INPUT | None |
| 55 | docx_to_pdf | normal | default | succeeded | libreoffice |  | True |
| 56 | docx_to_pdf | empty | overwrite_error | failed | libreoffice | INVALID_INPUT | None |
| 57 | docx_to_pdf | truncated | overwrite_overwrite | failed | libreoffice | TOOL_FAILED | None |
| 58 | docx_to_pdf | misextension | overwrite_rename | succeeded | libreoffice |  | True |
| 59 | docx_to_pdf | missing | no_allow_lossy | failed | libreoffice | INVALID_INPUT | None |
| 60 | epub_to_azw3 | normal | default | succeeded | calibre |  | True |
| 61 | epub_to_azw3 | empty | overwrite_error | failed | calibre | INVALID_INPUT | None |
| 62 | epub_to_azw3 | truncated | overwrite_overwrite | failed | calibre | TOOL_FAILED | None |
| 63 | epub_to_azw3 | misextension | overwrite_rename | failed | calibre | TOOL_FAILED | None |
| 64 | epub_to_azw3 | missing | no_allow_lossy | failed | calibre | INVALID_INPUT | None |
| 65 | png_to_heic | normal | default | succeeded | imagemagick |  | True |
| 66 | png_to_heic | empty | overwrite_error | failed | imagemagick | INVALID_INPUT | None |
| 67 | png_to_heic | truncated | overwrite_overwrite | failed | imagemagick | TOOL_FAILED | None |
| 68 | png_to_heic | misextension | overwrite_rename | succeeded | imagemagick |  | True |
| 69 | png_to_heic | missing | no_allow_lossy | failed | imagemagick | INVALID_INPUT | None |

N/A rows have an explicit reason in `pairwise.json` (missing route or
unavailable tool). Measured failures are expected for empty, truncated,
misextension and missing inputs; every success is verified and every
input hash is checked unchanged.
