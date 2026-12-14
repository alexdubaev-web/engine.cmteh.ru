"""Exercise table rendering through the real isolated preview build."""
import os
import subprocess
import sys
from lxml import html
from build_fixture import build_fixture

temporary, root = build_fixture()
slug = 'dizel-ploho-zavoditsya-na-holodnuyu'
out = root / 'dist/articles'
unchanged = {p.relative_to(out): p.read_bytes() for p in out.glob('*/index.html') if p.parent.name != slug}
body = root / 'data/article-cold-start.md'
body.write_text(body.read_text(encoding='utf-8') + '''

## Проверка экранирования

| Поле | Значение |
| :--- | ---: |
| <img src=x onerror=alert(1)> | [Безопасная ссылка](/category/injectors/) |
| [Вредная](javascript:alert) | [Внешняя](https://example.com/?a=1&b=2) |
| [Сетевая](//example.com/) | "кавычки" & текст |

После таблицы.

| Неполная | Таблица |
| --- | --- |
| Одна ячейка |

## Следующий раздел

Обычный абзац после неправильной таблицы.
''', encoding='utf-8')
result = subprocess.run([sys.executable, 'build.py'], cwd=root,
                        env={**os.environ, 'INDEXABLE': 'false', 'PUBLIC_SITE_URL': '', 'INDEXNOW_KEY': ''},
                        capture_output=True, text=True)
assert result.returncode == 0, result.stderr
page = html.fromstring((out / slug / 'index.html').read_bytes())
section = page.xpath('//section[h2[text()="Проверка экранирования"]]')[0]
assert len(section.xpath('.//table')) == 1
assert len(section.xpath('.//table/thead/tr/th[@scope="col"]')) == 2
assert len(section.xpath('.//table/tbody/tr')) == 3
assert '<img src=x onerror=alert(1)>' in section.text_content()
assert not section.xpath('.//img | .//script | .//*[@onerror]')
assert not section.xpath('.//a[starts-with(@href,"javascript:") or starts-with(@href,"//")]')
assert section.xpath('.//a[@href="/category/injectors/"]')
assert section.xpath('.//a[@href="https://example.com/?a=1&b=2"][@rel="noopener"]')
assert 'Одна ячейка' in section.text_content()
assert section.xpath('.//p[normalize-space()="После таблицы."]')
assert page.xpath('//section[h2[text()="Следующий раздел"]]/p[text()="Обычный абзац после неправильной таблицы."]')
assert all((out / name).read_bytes() == value for name, value in unchanged.items())
temporary.cleanup()
print('Article tables: real HTML, escaping, links, malformed fallback, section boundaries; 48 other article outputs unchanged: PASS')
