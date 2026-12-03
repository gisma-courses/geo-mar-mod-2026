#!/usr/bin/env python3
"""Package the published course blocks and their existing data archives."""

from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import yaml


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / 'data-local'
GITHUB_LIMIT = 100 * 1024**2
DATA_ARCHIVES = {
    '01-stadtklima': (),
    '02-starkniederschlag': (
        'marburg-lehrpaket-v1.zip',
        'marburg-suedviertel-1m-v1.zip',
        'marburg-hec-ras-v1.zip',
    ),
}


def block_navigation(entries, prefix):
    local_entries = []
    for entry in entries:
        if 'href' in entry:
            local_entries.append({**entry, 'href': entry['href'].removeprefix(prefix)})
        else:
            local_entries.append({**entry, 'contents': block_navigation(entry['contents'], prefix)})
    return local_entries


def local_page(path, site, included_data):
    content = path.read_text(encoding='utf-8')
    content = re.sub(r'\naliases:\n(?:  - /[^\n]+\n)+', '\n', content, count=1)
    content = re.sub(r'\]\((?:\.\./)+index\.qmd(?=[#)])', f']({site}/index.html', content)
    content = re.sub(r'\]\(\.\./\.\./(\d{2}-[^/]+/pages/[^)#]+)\.qmd(?=[#)])',
                     lambda match: f']({site}/blocks/{match[1]}.html', content)

    def data_link(match):
        filename = match[1]
        directory = '../data-local' if filename in included_data else f'{site}/data-local'
        return f']({directory}/{filename})'

    content = re.sub(r'\]\(\.\./\.\./\.\./data-local/([^()]+\.zip)\)', data_link, content)
    return content.replace('blocks/02-starkniederschlag/scripts/schritt.sh', 'scripts/schritt.sh')


def package(block, source_config):
    path_prefix = f'blocks/{block}/'
    source = ROOT / path_prefix
    name = f'block-{block}'
    included_data = DATA_ARCHIVES[block]
    site = source_config['website']['site-url'].rstrip('/')
    render = [entry.removeprefix(path_prefix) for entry in source_config['project']['render']
              if entry.startswith(path_prefix)]
    sidebar = source_config['website']['sidebar'][0]
    section = next(entry for entry in sidebar['contents'] if entry.get('contents')
                   and entry['contents'][0].get('href', '').startswith(path_prefix))
    title = section['section']
    navigation = block_navigation(section['contents'], path_prefix)
    start = navigation[0]['href']
    resources = [entry.removeprefix(path_prefix) for entry in source_config['project']['resources']
                 if entry.startswith(path_prefix)]
    resources.extend(f'data-local/{filename}' for filename in included_data)
    local_config = {
        'project': {'type': 'website', 'output-dir': '_site',
                    'render': ['index.qmd', *render], 'resources': resources},
        'lang': source_config['lang'],
        'website': {'title': title, 'page-navigation': True,
                    'sidebar': {'style': sidebar['style'], 'collapse-level': sidebar['collapse-level'],
                                'contents': [{'href': 'index.qmd', 'text': 'Start'}, *navigation]}},
        'execute': {**source_config['execute'], 'eval': False},
        'format': source_config['format'],
    }
    readme = (f'# {title}\n\n'
              f'Entpacken Sie das ZIP und öffnen Sie [{Path(start).name}]({start}). '
              'Für die lokale Kursansicht öffnen Sie ein Terminal im entpackten Ordner '
              'und führen `quarto preview` aus.\n')
    homepage = f'---\ntitle: "{title}"\n---\n\n[Einstieg und Arbeitsauftrag]({start})\n'
    if included_data:
        readme += ('\nDie Modellpakete liegen unter `data-local/`. Kopieren Sie das gewünschte '
                   'ZIP bei Bedarf in Ihren Download-Ordner und folgen Sie der Startanleitung. '
                   f'[Mühlkanal-Paket separat herunterladen]({site}/data-local/marburg-muehlkanal-v1.zip).\n')
    else:
        readme += '\nDie vorhandenen Links zu Luftbildern und Temperaturdaten stehen in den Kursseiten.\n'

    destination = DOWNLOADS / f'{name}.zip'
    with NamedTemporaryFile(dir=DOWNLOADS, suffix='.partial', delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, 'w', compression=ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr(f'{name}/START.md', readme)
            archive.writestr(f'{name}/index.qmd', homepage)
            archive.writestr(f'{name}/_quarto.yml', yaml.safe_dump(local_config, allow_unicode=True, sort_keys=False))
            pages = [source / page for page in render]
            pages.extend((source / 'pages').glob('_*.qmd'))
            for page in pages:
                archive.writestr(f'{name}/{page.relative_to(source).as_posix()}', local_page(page, site, included_data))
            for directory in ('images', 'scripts'):
                for asset in sorted((source / directory).rglob('*')):
                    if asset.is_file() and '__pycache__' not in asset.parts:
                        archive.write(asset, f'{name}/{asset.relative_to(source).as_posix()}')
            for stylesheet in sorted((ROOT / 'css').iterdir()):
                if stylesheet.is_file():
                    archive.write(stylesheet, f'{name}/css/{stylesheet.name}')
            if block == '01-stadtklima':
                archive.write(ROOT / 'geo-mar-mod-2026.Rproj', f'{name}/stadtklima.Rproj')
            for filename in included_data:
                archive.write(DOWNLOADS / filename, f'{name}/data-local/{filename}', compress_type=ZIP_STORED)
        size = temporary.stat().st_size
        if size > GITHUB_LIMIT:
            raise ValueError(f'{destination.name} überschreitet das GitHub-Limit von 100 MiB ({size / 1024**2:.2f} MiB)')
        temporary.chmod(0o644)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    print(f'{destination.relative_to(ROOT)} ({size / 1024**2:.2f} MiB)')


if __name__ == '__main__':
    config = yaml.safe_load((ROOT / '_quarto.yml').read_text(encoding='utf-8'))
    DOWNLOADS.mkdir(exist_ok=True)
    for block in DATA_ARCHIVES:
        package(block, config)
