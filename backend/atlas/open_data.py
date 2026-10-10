"""Download helpers for official open-data registers published through data.gov.lv.

Every catalogue entry is checked (publisher organisation and licence) before a
file is read. Downloads go only to fixed HTTPS hosts, never follow redirects and
stop at a size cap. Exact bytes are archived content-addressed under ``.runtime``.
"""

import hashlib
import json
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, build_opener

from .crawler import USER_AGENT
from .ptac_licences import NoRedirect, timestamp

CATALOG = 'https://data.gov.lv/dati/api/3/action/package_show?'
DATASET = 'https://data.gov.lv/dati/dataset/'
RUNTIME = Path(__file__).resolve().parents[2] / '.runtime'
CHUNK = 1024 * 1024


def _open(url, hosts):
    parsed = urlparse(url)
    if (
        parsed.scheme != 'https'
        or parsed.hostname not in hosts
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError(f'Unexpected source host: {parsed.hostname}')
    request = Request(url, headers={'User-Agent': USER_AGENT})
    return build_opener(NoRedirect).open(request, timeout=120)


def read_url(url, maximum, hosts=('data.gov.lv',)):
    with _open(url, hosts) as response:
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError('Source exceeds size limit')
    return body


def read_response(url, maximum, hosts=('data.gov.lv',)):
    """(body, Last-Modified as an aware datetime or None): live files carry their own export date."""
    with _open(url, hosts) as response:
        body = response.read(maximum + 1)
        stamp = response.headers.get('Last-Modified')
    if len(body) > maximum:
        raise ValueError('Source exceeds size limit')
    return body, parsedate_to_datetime(stamp) if stamp else None


def download(url, path, maximum, hosts=('data.gov.lv',)):
    """Stream a large file to ``path``; returns (sha256, byte size)."""
    digest, size = hashlib.sha256(), 0
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + '.part')
    with _open(url, hosts) as response, partial.open('wb') as out:
        while chunk := response.read(CHUNK):
            size += len(chunk)
            if size > maximum:
                raise ValueError('Source exceeds size limit')
            digest.update(chunk)
            out.write(chunk)
    partial.replace(path)
    return digest.hexdigest(), size


def package(name, organization, licence, read=read_url):
    """CKAN package metadata after publisher and licence checks."""
    envelope = json.loads(read(CATALOG + urlencode({'id': name}), 1024 * 1024))
    if envelope.get('success') is not True:
        raise ValueError(f'Catalogue request failed: {name}')
    result = envelope['result']
    if (result.get('organization') or {}).get('name') != organization:
        raise ValueError(f'Unexpected publisher: {name}')
    if str(result.get('license_id', '')).lower() != licence.lower():
        raise ValueError(f'Licence changed; review required: {name}')
    return result


def newest_resource(result, fmt='CSV', url_prefix='https://data.gov.lv/'):
    resources = [
        r
        for r in result.get('resources', [])
        if str(r.get('format', '')).upper().lstrip('.') == fmt and str(r.get('url', '')).startswith(url_prefix)
    ]
    if not resources:
        raise ValueError(f'No {fmt} resource: {result.get("name")}')
    oldest = datetime.min.replace(tzinfo=UTC)
    return max(resources, key=lambda r: timestamp(r.get('last_modified') or r.get('created')) or oldest)


def archive_raw(folder, body, modified, suffix='.csv'):
    """Keep the exact downloaded bytes; identical content is stored once."""
    digest = hashlib.sha256(body).hexdigest()
    stamp = modified.strftime('%Y%m%dT%H%M%SZ') if modified else 'undated'
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{stamp}-{digest[:16]}{suffix}'
    if not path.exists():
        path.write_bytes(body)
    return digest, path


def source_entry(source_key, register, family, kind, result, resource, *, publisher, acquired, digest, size,
                 rows, labels, dataset_url=None):  # fmt: skip
    """Provenance row in the licence/register-fact source shape."""
    return {
        'source_key': source_key,
        'register': register,
        'family': family,
        'kind': kind,
        'title': result.get('title') or labels.get('family') or family,
        'publisher': publisher,
        'dataset_url': dataset_url or DATASET + result['name'],
        'package_name': result['name'],
        'resource_id': resource['id'],
        'resource_url': resource['url'],
        'licence_id': result['license_id'],
        'source_modified_at': timestamp(resource.get('last_modified')),
        'metadata_modified_at': timestamp(result.get('metadata_modified')),
        'acquired_at': acquired,
        'sha256': digest,
        'byte_size': size,
        'row_count': rows,
        'labels': labels,
    }
