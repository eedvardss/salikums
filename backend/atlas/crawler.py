"""The one identity every outgoing fetcher (website enrichment, importers, source lookups) presents.

Plain ``Salikums/1.0`` until the operator publishes a contact page; then set
``ATLAS_CONTACT_URL`` (an absolute public URL, e.g. https://salikums.lv/about) and
it is appended as ``(+URL)``. Robots.txt rules are matched on the token ``Salikums``.
"""

import os

PRODUCT_TOKEN = 'Salikums'
_CONTACT = os.environ.get('ATLAS_CONTACT_URL', '').strip()
USER_AGENT = f'{PRODUCT_TOKEN}/1.0 (+{_CONTACT})' if _CONTACT else f'{PRODUCT_TOKEN}/1.0'
