"""Versioned, future-only product information presentation."""
VERSION = 'manufacturer-brand-options-v1'

def normalize_product_info(markdown):
    import re
    section = ''
    lines = []
    for line in markdown.splitlines(keepends=True):
        if line.startswith('## '):
            section = line[3:].strip()
        if section == '상품 정보':
            # Change only an exact label; the value bytes remain untouched.
            line = re.sub(r'^(\|\s*)소재별 옵션(\s*\|)', r'\1옵션\2', line)
        lines.append(line)
    return ''.join(lines)
