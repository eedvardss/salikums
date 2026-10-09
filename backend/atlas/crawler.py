"""The one identity every outgoing fetcher (website enrichment, importers, source lookups) presents.

Site owners can recognise the bot, read what it is for and reach the operator.
``ATLAS_CONTACT_URL`` should be an absolute public URL in production (for
example https://salikums.lv/about); without it the default is the relative path
``/about``. Robots.txt rules are matched on the product token ``SalikumsBot``.
"""

import os

PRODUCT_TOKEN = 'SalikumsBot'
USER_AGENT = f'{PRODUCT_TOKEN}/1.0 (+{os.environ.get("ATLAS_CONTACT_URL", "").strip() or "/about"})'
