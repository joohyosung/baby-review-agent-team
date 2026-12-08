"""Side-effect-free canonical product identity, preserving legacy runner order."""


def product_identifier(product):
    value = product.get('source_product_id') or product.get('product_id') or product.get('product_identifier') or product.get('model')
    if value is None and isinstance(product.get('external_product_ids'), dict):
        external = product['external_product_ids']
        value = external.get('coupang_product_id') or external.get('coupang') or external.get('manufacturer_product_url')
    return str(value) if value is not None else ''
