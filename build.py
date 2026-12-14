from pathlib import Path
import sys,json,html,re,os,shutil,mimetypes,base64
from urllib.parse import quote,urlsplit
sys.path.insert(0,str(Path(__file__).parent/'data'))
from product_copy import COPY
from product_buying import BUYING
from seo import SEO, breadcrumbs, money, AVAILABILITY, description_paragraphs, html_to_markdown
from articles import ARTICLES
from pipeline_io import pipeline_lock,publish_files
import tempfile

ROOT=Path(__file__).parent
with pipeline_lock(ROOT):
 stage_context=tempfile.TemporaryDirectory(prefix='.build-stage-',dir=ROOT)
 stage=Path(stage_context.name)
 OUT=stage/'dist'
 OUT.mkdir()
 shutil.copytree(ROOT/'public/assets',OUT/'assets')
 P=json.loads((ROOT/'data/products.json').read_text(encoding='utf-8'))
 if set(BUYING)!={p['sku'] for p in P}:raise ValueError('Buying guidance must cover every catalog SKU exactly once')
 for sku,guide in BUYING.items():
  if not guide.get('lead') or not guide.get('request_hint') or not 2<=len(guide.get('checklist',[]))<=3:raise ValueError(f'Incomplete buying guidance for {sku}')
 TECHNICAL=json.loads((ROOT/'data/product_technical.json').read_text(encoding='utf-8')) if (ROOT/'data/product_technical.json').exists() else {}
 if TECHNICAL and set(TECHNICAL)!={p['sku'] for p in P}:raise ValueError('Technical records must cover every catalog SKU exactly once')
 for sku,record in TECHNICAL.items():
  sources=record.get('sources',[]);source_indices={source['url']:i for i,source in enumerate(sources,1)}
  if len(source_indices)!=len(sources):raise ValueError(f'Duplicate technical source for {sku}')
  if any(urlsplit(source['url']).scheme!='https' or not urlsplit(source['url']).netloc for source in sources):raise ValueError(f'Non-HTTPS technical source for {sku}')
  refs={fact.get('source_url') for fact in record.get('facts',[])}
  if any(fact.get('evidence') not in ('A','B') for fact in record.get('facts',[]) if 'evidence' in fact):raise ValueError(f'Invalid technical fact evidence for {sku}')
  if any(url not in source_indices for url in refs):raise ValueError(f'Missing technical source association for {sku}')
  def check_paragraphs(items,field):
   for item in items:
    if not item.get('text') or item.get('evidence') not in ('A','B') or not item.get('source_urls'):
     raise ValueError(f'Invalid {field} evidence for {sku}')
    if any(url not in source_indices for url in item['source_urls']):raise ValueError(f'Missing {field} source association for {sku}')
    refs.update(item['source_urls'])
  check_paragraphs(record.get('overview',[]),'overview')
  for section in record.get('sections',[]):
   if not section.get('id') or not section.get('title') or not section.get('paragraphs'):raise ValueError(f'Incomplete technical section for {sku}')
   check_paragraphs(section['paragraphs'],'section')
   if 'models' in section:
    if not section.get('models') or section.get('model_evidence') not in ('A','B') or not section.get('model_source_urls') or any(not isinstance(model,str) or not model.strip() for model in section['models']):raise ValueError(f'Invalid model compatibility evidence for {sku}')
    if any(url not in source_indices for url in section['model_source_urls']):raise ValueError(f'Missing model compatibility source for {sku}')
    refs.update(section['model_source_urls'])
  kit=record.get('kit_contents')
  if kit:
   if not kit.get('title'):raise ValueError(f'Missing kit title for {sku}')
   check_paragraphs(kit.get('intro',[]),'kit intro');check_paragraphs(kit.get('notes',[]),'kit note')
   for group in kit.get('groups',[]):
    if not group.get('title'):raise ValueError(f'Missing kit group title for {sku}')
    for item in group.get('items',[]):
     if not item.get('position') or not item.get('part_number') or not item.get('name') or 'quantity' not in item or isinstance(item.get('quantity'),bool) or item.get('quantity') is not None and not isinstance(item.get('quantity'),(int,float,str)) or item.get('note') is not None and not isinstance(item.get('note'),str) or item.get('evidence') not in ('A','B') or not item.get('source_urls'):
      raise ValueError(f'Invalid kit item evidence for {sku}')
     if any(url not in source_indices for url in item['source_urls']):raise ValueError(f'Missing kit item source association for {sku}')
     refs.update(item['source_urls'])
  if refs!=set(source_indices):raise ValueError(f'Technical sources must match referenced evidence for {sku}')
 STOCK_DATA=json.loads((ROOT/'data/stock.json').read_text(encoding='utf-8')) if (ROOT/'data/stock.json').exists() else {}
 STOCK=STOCK_DATA.get('items',{})
 for p in P:p['stockQuantity']=STOCK.get(p['id'],{}).get('quantity')
 images={x['id']:x for x in json.loads((ROOT/'data/images.json').read_text(encoding='utf-8'))} if (ROOT/'data/images.json').exists() else {}
 for p in P:p.update(images.get(p['id'],{}));p['copy']=COPY[p['sku']];p['note']=p['copy'][0];p['technical']=TECHNICAL.get(p['sku'],{})
 origin=os.environ.get('PUBLIC_SITE_URL','').rstrip('/')
 indexable=os.environ.get('INDEXABLE','false')=='true' and bool(re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::\d+)?',origin))
 analytics_enabled=indexable and origin=='https://engine.cmteh.ru'
 if origin and not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::\d+)?',origin):raise ValueError('PUBLIC_SITE_URL must be an HTTPS origin without a path')
 preview='https://cm-techno-diesel.alexdubaev.chatgpt.site'
 base=origin or preview
 CATS={'injectors':('Форсунки','Дизельные форсунки и насос-форсунки','Форсунки Common Rail, насос-форсунки и другие позиции для дизельных двигателей. Сверьте полный артикул и данные двигателя: форсунка в сборе и её компоненты являются разными деталями.'),'pumps':('Насосы','ТНВД и топливные насосы','ТНВД и насосы впрыска Bosch, Delphi, Denso и John Deere. Для подбора сверьте полный номер насоса, его назначение и данные двигателя.'),'nozzles':('Распылители','Распылители дизельных форсунок','Распылители Bosch, Delphi и John Deere являются отдельными компонентами форсунок. Подберите позицию по маркировке распылителя и номеру форсунки; состав комплекта уточните перед заказом.'),'valves':('Клапаны','Клапаны и регуляторы дизельной топливной системы','В каталоге есть клапаны SCV, IMV и HPV. SCV/IMV дозируют топливо на входе насоса, а HPV регулирует давление; обозначения не означают взаимозаменяемость. Сверьте номер и узел.'),'other':('Компоненты и другие запчасти','Компоненты топливной системы и двигателя','В разделе есть топливные рампы, насосы подкачки, блок управления, ремкомплект форсунки и комплект для ремонта двигателя. Сверьте артикул и назначение позиции, а состав каждого комплекта уточните перед заказом.')}
 CATEGORY_ARTICLES={'injectors':['podbor-po-artikulu','forsunka-ili-raspylitel'],'pumps':['tnvd-pered-zakazom','podbor-po-artikulu'],'nozzles':['forsunka-ili-raspylitel','podbor-po-artikulu'],'valves':['klapan-scv-ili-imv-podbor','podbor-po-artikulu'],'other':['spisok-zapchastey-dlya-zakaza','podbor-po-artikulu']}
 BRAND_COPY={'bosch':('Бош','В каталоге Bosch есть форсунки, насосы, распылители и отдельные компоненты топливной системы. Сверяйте номер детали, двигатель и требуемую комплектность.'),'delphi':('Делфи','В каталоге Delphi представлены форсунки, насосы, распылители и клапаны. Проверьте полное обозначение: близкие номера могут относиться к разным узлам.'),'denso':('Денсо','В каталоге Denso есть форсунки, насосы и компоненты топливной системы. Для подбора сверьте артикул с маркировкой и данными двигателя.'),'john-deere':('Джон Дир','Запчасти John Deere: форсунки, ТНВД, насосы подкачки, распылители, клапаны, ЭБУ и комплект ремонта двигателя. Подбор по артикулу, цены с НДС и доставка по России.'),'vdo':('Ви Ди О','В каталоге VDO / Vitesco есть форсунка Common Rail. Перед заказом сверьте полный номер детали и данные двигателя.')}
 BRANDS={'bosch':'Bosch','delphi':'Delphi','denso':'Denso','john-deere':'John Deere','vdo':'VDO / Vitesco (Aumovio)'}
 def e(s):return html.escape(str(s),quote=True)
 def js(o):return json.dumps(o,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
 def document(path):
  source=(ROOT/'docs'/path).read_text(encoding='utf-8').splitlines()
  blocks=[]; paragraph=[]
  def flush():
   if paragraph:
    text=' '.join(paragraph)
    text=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',lambda m:f'<a href="{e(m.group(2))}"'+(' target="_blank" rel="noopener"' if m.group(2).startswith('https://') else '')+f'>{e(m.group(1))}</a>',text)
    blocks.append('<p>'+text+'</p>');paragraph.clear()
  for line in source:
   if line.startswith('# '):flush()
   elif line.startswith('## '):flush();blocks.append('<h2>'+e(line[3:])+'</h2>')
   elif not line.strip():flush()
   else:paragraph.append(line.replace('**',''))
  flush();return '<div class="wrap read-content">'+''.join(blocks)+'</div>'
 def icon(name):
  paths={'arrow':'<path d="M4 12h16m-6-6 6 6-6 6"/>','down':'<path d="M12 4v16m-6-6 6 6 6-6"/>','plus':'<path d="M12 5v14M5 12h14"/>','search':'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>','bag':'<path d="M5 7h14l1 14H4L5 7Z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>','menu':'<path d="M4 7h16M4 12h16M4 17h16"/>','part':'<path d="m8 3 8 0 3 5-3 5H8L5 8l3-5ZM9 13v7h6v-7M5 8h14"/><circle cx="12" cy="8" r="2"/>','document':'<path d="M6 3h9l4 4v14H6V3Zm9 0v5h4M9 12h7M9 16h5"/>'}
  return f'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">{paths[name]}</svg>'
 DIMENSIONS=json.loads((ROOT/'data/image-dimensions.json').read_text(encoding='utf-8'))
 seo=SEO(ROOT,OUT,base,indexable,P,CATS)
 for p in P:p['name']=seo.product_name(p)
 seo.state_root=stage/'data'
 seo.state_root.mkdir()
 if (ROOT/'data/seo-changes.json').exists():shutil.copy2(ROOT/'data/seo-changes.json',seo.state_root/'seo-changes.json')
 def picture(p,detail=False):
  if not p.get('image'):return f'<div class="placeholder">{icon("part")}<small>Фото уточняется</small></div>'
  width,height=DIMENSIONS[p['image']]
  alt=seo.product_name(p)
  props='loading="eager" fetchpriority="high" itemprop="image"' if detail else 'loading="lazy"'
  return f'<img src="{p["image"]}" alt="{e(alt)}" title="{e(alt)}" width="{width}" height="{height}" {props} decoding="async">'
 def stock_label(p):
  state=seo.availability(p)
  if not state:return '<div class="stock-badge">Наличие уточняется</div>'
  label=AVAILABILITY[state]
  if p.get('stockQuantity') is not None:label+=': '+str(p['stockQuantity'])+' шт.'
  return f'<div class="stock-badge">{e(label)}</div>'
 def technical_section(p):
  record=TECHNICAL.get(p['sku'])
  if not record:return ''
  def paragraphs(items):
   return ''.join(f'<p>{e(item["text"])}</p>' for item in items)
  blocks=[]
  if record.get('facts'):
   facts=''.join(f'<div><dt>{e(fact["label"])}</dt><dd>{e(fact["value"])}</dd></div>' for fact in record.get('facts',[]))
   blocks.append(f'<section class="product-description" id="technical"><h2>Технические характеристики</h2><div><dl class="specs">{facts}</dl></div></section>')
  for section in record.get('sections',[]):
   models=''
   if section.get('models'):
    models='<details class="product-models-details"><summary>Все модели из каталога производителя ('+str(len(section['models']))+')</summary><ul class="product-models">'+''.join('<li>'+e(model)+'</li>' for model in section['models'])+'</ul></details>'
   blocks.append(f'<section class="product-description" id="technical-{e(section["id"])}"><h2>{e(section["title"])}</h2><div>{paragraphs(section["paragraphs"])}{models}</div></section>')
  kit=record.get('kit_contents')
  if kit:
   groups=[]
   for group in kit.get('groups',[]):
    rows=''.join('<tr><td>'+e(item['position'])+'</td><td>'+e(item['part_number'])+'</td><td>'+e(item['name'])+'</td><td>'+('' if item.get('quantity') is None else e(item['quantity']))+'</td><td>'+e(item.get('note',''))+'</td></tr>' for item in group.get('items',[]))
    groups.append(f'<h3>{e(group["title"])}</h3><div class="product-table-scroll" role="region" tabindex="0" aria-label="Состав комплекта: {e(group["title"])}"><table class="product-spec-table"><thead><tr><th scope="col">Поз.</th><th scope="col">Номер детали</th><th scope="col">Наименование</th><th scope="col">Количество</th><th scope="col">Примечание</th></tr></thead><tbody>{rows}</tbody></table></div>')
   blocks.insert(1 if record.get('facts') else 0,f'<section class="product-description" id="kit-contents"><h2>{e(kit["title"])}</h2><div>{paragraphs(kit.get("intro",[]))}{"".join(groups)}{paragraphs(kit.get("notes",[]))}</div></section>')
  return ''.join(blocks)
 def buying_section(p):
  return f'<p class="product-fitment-cta" id="fitment"><a class="text-link" href="#selection">Задать вопрос о {e(p["sku"])} {icon("arrow")}</a></p>'
 def buying_terms(p):
  company=seo.commerce['company']
  terms=''.join(f'<div><dt>{label}</dt><dd>{e(company[key])}</dd></div>' for key,label in [('payment_terms','Оплата'),('delivery_terms','Доставка'),('warranty_terms','Гарантия'),('dispatch_terms','Отгрузка')] if company.get(key))
  return f'<section class="product-description" id="order-details"><h2>Покупка и доставка</h2><div><p>Добавьте {e(p["sku"])} в корзину, укажите количество и отправьте заказ. Для расчёта доставки напишите город получения.</p><dl class="purchase-terms">{terms}</dl><a class="text-link" href="/delivery/">Подробнее о доставке и оплате {icon("arrow")}</a></div></section>'
 def product_meta_description(p):
  overview=description_paragraphs(p)
  lead=overview[0].split('. ',1)[0].rstrip('.') if overview else seo.product_name(p)
  lead=re.sub(r'^(?:'+re.escape(p['brand'])+r'\s+)?'+re.escape(p['sku'])+r'\s*:\s*',p['sku']+' ',lead)
  parts=[lead+'.']
  for fact in p.get('technical',{}).get('facts',[]):
   if any(term in fact['label'].lower() for term in ('серия','семейство','двигатель','цилиндро-поршневые')) and fact['value'] not in lead:
    parts.append(fact['label']+': '+fact['value']+'.')
    break
  state=seo.availability(p)
  if state:
   label=AVAILABILITY[state]
   if state in ('InStock','LimitedAvailability') and p.get('stockQuantity') is not None:label+=': '+str(p['stockQuantity'])+' шт.'
   parts.append(label.rstrip('.')+'.')
  parts.extend(['Цена с НДС.','Оплата по счёту.','Доставка по России.'])
  return ' '.join(parts)
 def card(p):
  return f'''<article class="product-card" data-id="{p['id']}" data-category="{p['category']}" data-brand="{e(p['brand'])}" data-price="{p['price']}" data-search="{e(' '.join(p['codes'])+' '+p['name']+' '+p['brand'])}"><a class="product-image" href="/catalog/{p['id']}/" aria-label="{e(p['name'])}">{picture(p)}</a><div class="product-info"><div class="brand-label">{e(p['brand'])}</div>{stock_label(p)}<a href="/catalog/{p['id']}/" class="product-name"><span class="sku">{e(p['sku'])}</span>{e(p['name'][len(p['sku']):])}</a><div class="product-bottom"><div class="price">{money(p['price'])} ₽</div><div class="product-actions"><button class="btn small" data-add="{p['id']}" aria-label="Добавить {e(p['sku'])} в корзину">{icon('plus')} В корзину</button><a class="detail-link" href="/catalog/{p['id']}/">Подробнее {icon("arrow")}</a></div></div></div></article>'''
 def form(kind,product=None):
  context=(f'<p class="full">Запрос по детали: <strong>{e(product["name"])}</strong></p>' if product else '')
  product_attr=f' data-product-id="{e(product["id"])}"' if product else ''
  request_hint=BUYING[product['sku']]['request_hint'] if product else 'Например: форсунка 0445120075, 2 шт.; модель двигателя…'
  return f'''<form class="form order-form ym-hide-content" data-kind="{kind}"{product_attr}>{context}<p class="full">Фото маркировки отправьте на <a href="mailto:info@cmteh.ru">info@cmteh.ru</a>, указав артикул и контакт для ответа.</p><label>Имя<input class="ym-disable-keys" name="name" autocomplete="name" placeholder="Как к вам обращаться" minlength="2" maxlength="100" required></label><label>Телефон или email<input class="ym-disable-keys" name="contact" autocomplete="off" placeholder="Для ответа" maxlength="160" required></label><label class="full">Артикулы и данные техники<textarea class="ym-disable-keys" name="comment" maxlength="5000" placeholder="{e(request_hint)}"></textarea></label><div class="trap" aria-hidden="true"><label>Не заполняйте это поле<input name="website" tabindex="-1" autocomplete="off"></label></div><label class="consent full"><input type="checkbox" name="consent" required><input type="hidden" name="consentVersion" value="2026-10-06"><span>Согласен на <a href="/consent/" target="_blank" rel="noopener">обработку персональных данных</a> для ответа на обращение. <a href="/privacy/" target="_blank" rel="noopener">Политика обработки данных</a></span></label><button class="btn full" type="submit">Отправить запрос {icon('arrow')}</button><div class="form-status full" role="status" aria-live="polite"></div><button class="export-button full" type="button" data-export hidden>Сохранить список в файл</button></form>'''
 HEADER=f'''<a class="skip" href="#main">Перейти к содержанию</a><header class="header"><div class="wrap header-inner"><a href="/" class="logo" aria-label="СМ ТЕХНО - главная"><img src="/assets/logo.webp" alt="СМ ТЕХНО - запчасти для спецтехники" width="200" height="74"></a><nav class="nav" id="navigation" aria-label="Основная навигация"><a href="/catalog/">Каталог</a><a href="/#selection">Подбор запчастей</a><a href="/#how-to-order">Как заказать</a><a href="/delivery/">Доставка и оплата</a><a href="/articles/">Статьи</a><a href="/about/">О компании</a><a href="/contacts/">Контакты</a></nav><button class="btn outline cart-button" data-cart-open>{icon('bag')} Корзина <span class="count" data-cart-count>0</span></button><button class="menu-toggle" aria-label="Открыть меню" aria-expanded="false" aria-controls="navigation">{icon('menu')}</button></div></header>'''
 footer_company=seo.commerce['company']
 footer_requisites=''.join(f'<span>{label}: {e(footer_company[key])}</span>' for key,label in [('legal_name','Продавец'),('postal_address','Юридический адрес'),('inn','ИНН'),('ogrn','ОГРН')] if footer_company.get(key))
 FOOTER='''<footer class="footer"><div class="wrap"><div class="footer-top"><div class="footer-brand"><a href="/"><img src="/assets/logo.webp" alt="СМ ТЕХНО" width="180" height="66" loading="lazy"></a><p>Запчасти для дизельной техники.<br>Подбор по артикулу. Продажи по всей России.</p></div><nav class="footer-nav" aria-label="Каталог в подвале"><strong>Каталог</strong><a href="/catalog/">Весь каталог</a><a href="/category/injectors/">Дизельные форсунки</a><a href="/category/pumps/">Топливные насосы</a><a href="/category/nozzles/">Распылители</a><a href="/category/valves/">Клапаны и регуляторы</a><a href="/category/other/">Компоненты и ремкомплекты</a></nav><nav class="footer-nav" aria-label="Информация"><strong>Покупателям</strong><a href="/#how-to-order">Как заказать</a><a href="/delivery/">Доставка и оплата</a><a href="/articles/">Статьи</a><a href="/#selection">Подбор запчастей</a><a href="/about/">О компании</a><a href="/contacts/">Контакты</a></nav></div><div class="footer-requisites">'''+footer_requisites+'''</div><div class="footer-bottom"><span>© 2026 СМ ТЕХНО</span><span>Названия производителей и артикулы используются для идентификации запчастей.</span><a href="/privacy/">Обработка данных</a><a href="/delivery/#terms">Условия продажи</a>'''+('<button class="analytics-preferences" type="button" data-analytics-preferences>Cookie и аналитика</button>' if analytics_enabled else '')+'''</div></div></footer>'''
 CART=f'''<dialog id="cart-dialog" aria-labelledby="cart-title"><div class="dialog-head"><h2 id="cart-title">Ваша корзина</h2><button class="close" data-cart-close aria-label="Закрыть корзину">×</button></div><div class="dialog-body"><div id="cart-items"></div><div id="cart-totals"></div><button class="export-button" data-export type="button">Сохранить список в файл</button>{form('cart')}</div></dialog><div class="toast" role="status" aria-live="polite"></div>'''
 paths=[]
 def page(path,title,description,content,schema=None,listing_items=None):
  document=seo.render(path,title,description,content,schema,HEADER,FOOTER,CART,analytics_enabled,listing_items)
  target=OUT/(path.strip('/')+'/index.html' if path!='/' else 'index.html');target.parent.mkdir(parents=True,exist_ok=True);target.write_text(document,encoding='utf-8');paths.append(path)
  if path!='/404/':
   (target.parent/'index.md').write_text(html_to_markdown(content,base+path),encoding='utf-8')
   seo.markdown_pages[path]=(title,description)
 def crumbs(items):return breadcrumbs(items)
 def catalog(items,category='',full=False,brand=''):
  tabs='<a class="tab '+('active' if not category else '')+'" href="/catalog/" data-filter="">Все запчасти</a>'+''.join(f'<a href="/category/{k}/" class="tab {"active" if k==category else ""}" data-filter="{k}">{v[0]}</a>' for k,v in CATS.items())
  options=''.join(f'<option value="{e(v)}" {"selected" if v==brand else ""}>{e(v)}</option>' for v in BRANDS.values() if any(item['brand']==v for item in items))
  more=f'<button class="btn outline" id="show-more">Показать ещё {icon("down")}</button>' if full else f'<a class="btn outline" href="/catalog/">Посмотреть весь каталог {icon("arrow")}</a>'
  return f'''<div class="catalog" data-limit="{12 if full else 8}" data-default-category="{category}"><nav class="tabs" aria-label="Категории запчастей">{tabs}</nav><div class="filters"><label class="field-search">{icon('search')}<span class="sr-only">Артикул или название</span><input class="ym-disable-keys" id="catalog-search" type="search" placeholder="Артикул или название" autocomplete="off"></label><label><span class="sr-only">Бренд</span><select id="brand-filter"><option value="">Все бренды</option>{options}</select></label><label><span class="sr-only">Сортировка</span><select id="sort-filter"><option value="default">По умолчанию</option><option value="price-asc">Сначала дешевле</option><option value="price-desc">Сначала дороже</option><option value="name">По артикулу</option></select></label></div><div class="grid" id="product-grid">{''.join(card(p) for p in items)}</div><div class="empty-state" hidden><h3>Ничего не найдено</h3><p>Проверьте номер или опишите нужную деталь в запросе.</p><button class="btn outline" data-reset style="margin-top:20px">Сбросить фильтры</button> <a class="btn outline" href="#selection" data-inquiry-search>Запросить эту деталь</a></div><div class="catalog-bottom">{more}<p><span id="result-count" aria-live="polite">{len(items)} позиций</span> · Цены указаны в рублях с НДС. Наличие и доставку уточним перед заказом.</p></div></div>'''
 def article_card(a):return f'''<article class="article-card"><div class="article-meta"><span>{a['category']}</span><span>{a['time']}</span></div><h3><a href="/articles/{a['slug']}/">{a['title']}</a></h3><p>{a['lead']}</p><a class="text-link" href="/articles/{a['slug']}/">Читать статью {icon('arrow')}</a></article>'''
 def inline_markdown(text):
  pattern=r'\[([^\]]+)\]\(([^)]+)\)'
  text=re.sub(r'\*\*([^*]+)\*\*',r'\1',text);parts=[];cursor=0
  for match in re.finditer(pattern,text):
   parts.append(e(text[cursor:match.start()]));label,url=match.groups();parsed=urlsplit(url)
   if not ((parsed.scheme=='https' and parsed.netloc) or (url.startswith('/') and not url.startswith('//'))):parts.append(e(match.group(0)))
   else:parts.append(f'<a href="{e(url)}"'+(' target="_blank" rel="noopener"' if parsed.scheme=='https' else '')+f'>{e(label)}</a>')
   cursor=match.end()
  parts.append(e(text[cursor:]));return ''.join(parts)
 def article_body(a):
  if not a.get('bodyFile'):
   return ''.join(f'<section><h2>{e(h)}</h2><p>{e(p)}</p></section>' for h,p in a['sections'])
  lines=(ROOT/a['bodyFile']).read_text(encoding='utf-8').splitlines();blocks=[];paragraph=[];items=[];heading=None
  def flush():
   nonlocal paragraph,items
   if paragraph:
    text=' '.join(paragraph)
    if text!=a.get('lead'):blocks.append('<p>'+inline_markdown(text)+'</p>')
    paragraph=[]
   if items:blocks.append('<ul>'+''.join('<li>'+inline_markdown(x)+'</li>' for x in items)+'</ul>');items=[]
  skip_until=0
  for index,line in enumerate(lines):
   if index<skip_until:continue
   if line.startswith('|'):
    end=index
    while end<len(lines) and lines[end].startswith('|'):end+=1
    rows=[row.strip().strip('|').split('|') for row in lines[index:end]]
    columns=len(rows[0])
    if len(rows)>=3 and columns>=2 and all(len(row)==columns for row in rows) and all(re.fullmatch(r':?-{3,}:?',cell.strip()) for cell in rows[1]):
     flush();label=e((heading or 'Данные статьи')+': таблица')
     header=''.join('<th scope="col">'+inline_markdown(cell.strip())+'</th>' for cell in rows[0])
     body=''.join('<tr>'+''.join('<td>'+inline_markdown(cell.strip())+'</td>' for cell in row)+'</tr>' for row in rows[2:])
     blocks.append(f'<div class="product-table-scroll article-table-scroll" tabindex="0" role="region" aria-label="{label}"><table class="product-spec-table article-table"><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>')
     skip_until=end;continue
    paragraph.extend(row.replace('**','') for row in lines[index:end]);skip_until=end;continue
   if line.startswith('# '):flush()
   elif line.startswith('## '):
    flush()
    if heading is not None:blocks.append('</section>')
    heading=line[3:]
    if heading=='Источники' and a.get('products'):
     products=[]
     for sku in a['products']:
      matches=[p for p in P if p['sku']==sku]
      if len(matches)!=1 or matches[0]['category'] not in CATS:raise ValueError(f'Article references an unknown or ambiguous catalog SKU: {sku}')
      products.append(matches[0])
     blocks.append('<section class="article-products"><h2>Позиции для сверки перед заказом</h2><p>Это отдельные позиции каталога, а не рекомендация для любого двигателя. Перед заказом проверьте полный артикул и применимость по данным техники.</p><ul>'+''.join(f'<li><a href="/catalog/{e(p["id"])}/">{e(p["shortName"])} {e(p["brand"])} {e(p["sku"])}</a></li>' for p in products)+'</ul></section>')
    blocks.append('<section><h2>'+e(heading)+'</h2>')
   elif line.startswith('### '):flush();blocks.append('<h3>'+e(line[4:])+'</h3>')
   elif line.startswith('**Практический разбор'):flush()
   elif line.startswith('- '):items.append(line[2:])
   elif not line.strip():flush()
   else:paragraph.append(line.replace('**',''))
  flush()
  if heading is not None:blocks.append('</section>')
  return ''.join(blocks)
 def contact(product=None):
  heading=f'Подобрать<br><span>{e(product["sku"])}?</span>' if product else 'Помочь с<br><span>подбором?</span>'
  lead='Укажите количество, данные техники и город доставки.' if product else 'Напишите артикул или опишите, какая деталь нужна.'
  return f'''<section class="contact" id="selection"><div class="wrap contact-layout"><div><h2>{heading}</h2><p>{lead}</p><small>Укажите модель техники и двигателя, если знаете.</small></div>{form('inquiry',product)}</div></section>'''
 featured=sorted(P,key=lambda p:(not bool(p.get('image')),p['sourceRow']))
 hero=f'''<section class="hero"><div class="wrap hero-inner"><div class="hero-copy"><h1>Топливная аппаратура для дизельной спецтехники</h1><p>Форсунки, ТНВД, распылители и клапаны Bosch, Delphi, Denso, John Deere и VDO. Найдите деталь по артикулу или напишите нам для подбора.</p><form class="searchbox" action="/catalog/" id="hero-search"><label class="sr-only" for="hero-query">Поиск по артикулу</label><input class="ym-disable-keys" id="hero-query" name="q" type="search" placeholder="Введите артикул или название" autocomplete="off"><button aria-label="Найти запчасть" type="submit">{icon('arrow')}</button></form><div class="example">Например: 0445120075 или RE539764</div><a class="btn" href="#catalog">Перейти в каталог {icon('down')}</a></div><div class="hero-visual"><img src="/assets/hero.webp" alt="Иллюстрация компонентов дизельной топливной системы" width="1536" height="1024" fetchpriority="high"></div></div></section><div class="brands"><div class="wrap brand-row"><span><a class="brand-logo" href="/brands/bosch/"><img src="/assets/brand-bosch.webp" alt="Bosch" width="433" height="97"></a></span><span><a class="brand-logo" href="/brands/delphi/"><img src="/assets/brand-delphi.webp" alt="Delphi" width="573" height="180"></a></span><span><a class="brand-logo" href="/brands/denso/"><img src="/assets/brand-denso.webp" alt="DENSO" width="140" height="53"></a></span><span class="deere"><a class="brand-logo" href="/brands/john-deere/"><img src="/assets/brand-john-deere.webp" alt="John Deere" width="192" height="36"></a></span><span><a class="brand-logo" href="/brands/vdo/"><img src="/assets/brand-vdo.webp" alt="VDO" width="250" height="50"></a></span></div></div>'''
 faq=[('Как проверить, подойдёт ли деталь?','Сверьте полный артикул. Если остались сомнения, пришлите модель техники и двигателя, а также серийный номер.'),('Можно заказать несколько деталей?','Добавьте их в корзину, укажите количество и отправьте запрос. Итоговую цену и условия доставки подтвердим перед заказом.'),('Куда доставляете?','Отправляем заказы по России. Стоимость и срок зависят от города и выбранной транспортной компании.'),('Что делать, если артикула нет?','Опишите нужный узел и укажите модель техники. Фото маркировки отправьте на info@cmteh.ru, указав модель техники и контакт для ответа.'),('Цена и наличие актуальны?','Перед оформлением подтвердим цену, наличие и комплектность.')]
 priority_products=[p for sku in ('0445020089','0445020110','DZ10599','0445020540','0445120072') for p in P if p['sku']==sku]
 priority_labels={}
 for p in priority_products:
  if p['sku']=='DZ10599':priority_labels[p['sku']]='Комплект John Deere DZ10599'
  elif p['category']=='pumps':priority_labels[p['sku']]=f'{p["shortName"]} {p["brand"]} {p["sku"]}'
  elif p['category']=='injectors':priority_labels[p['sku']]=f'Форсунка {p["brand"]} {p["sku"]}'
  else:priority_labels[p['sku']]=f'{p["shortName"]} {p["brand"]} {p["sku"]}'
 priority_links=''.join(f'<li><a class="text-link" href="/catalog/{p["id"]}/">{e(priority_labels[p["sku"]])}</a></li>' for p in priority_products)
 category_links=''.join(f'<li><a class="text-link" href="/category/{key}/">{label}</a></li>' for key,label in [('injectors','Дизельные форсунки'),('pumps','Топливные насосы'),('nozzles','Распылители'),('valves','Клапаны и регуляторы'),('other','Компоненты и ремкомплекты')])
 home=hero+f'''<section class="section wrap" id="catalog"><div class="section-heading"><h2>Каталог запчастей</h2><p>{len(P)} позиций · {len(set(p['brand'] for p in P))} брендов</p></div>{catalog(featured[:8])}<div class="selection-note">{icon('document')}<h3>Начните с номера детали</h3><p>Сверьте маркировку с артикулом в каталоге. Если нужна помощь, укажите модель техники и двигателя.</p><a href="#selection" class="text-link">Запросить подбор {icon('arrow')}</a></div><div class="selection-note"><h3>Ищите по артикулу</h3><div><ul>{priority_links}</ul><p>Или выберите раздел:</p><ul>{category_links}</ul></div></div></section><section class="about-band" id="about"><div class="wrap about-layout"><h2>Запчасти для дизельной техники</h2><div><p>СМ ТЕХНО поставляет запчасти для дизельной техники по России. В каталоге есть форсунки Common Rail, ТНВД, распылители, клапаны и компоненты двигателя.</p><p>В карточках указаны артикулы, цены и технические данные. Для проверки применимости пришлите маркировку детали и данные двигателя.</p><a class="text-link" href="/catalog/">Весь каталог {icon('arrow')}</a></div></div></section><section class="section wrap" id="how-to-order"><h2>Как сделать заказ</h2><div class="steps"><div class="step"><div class="step-number">01</div><h3>Выберите детали</h3><p>Найдите позиции по артикулу и укажите количество.</p></div><div class="step"><div class="step-number">02</div><h3>Проверьте применимость</h3><p>Пришлите модель техники, двигателя и серийный номер.</p></div><div class="step"><div class="step-number">03</div><h3>Подтвердите заказ</h3><p>До оплаты согласуем цену, комплектность и доставку.</p></div></div></section>'''+contact()+f'''<section class="section wrap"><div class="section-heading"><h2>Полезно знать</h2><a class="text-link" href="/articles/">Все статьи {icon('arrow')}</a></div><div class="article-grid">{''.join(article_card(a) for a in ARTICLES[:3])}</div></section><section class="section wrap faq"><div class="faq-layout"><h2>Частые вопросы</h2><div>{''.join(f'<details><summary>{q}</summary><p>{a}</p></details>' for q,a in faq)}</div></div></section>'''
 company=seo.commerce['company'];company['legal_name']=company.get('legal_name') or 'ООО «СМ ТЕХНО»'
 company_rows=''.join(f'<div><dt>{label}</dt><dd>{e(company[key])}</dd></div>' for key,label in [('legal_name','Юридическое наименование'),('postal_address','Юридический адрес'),('inn','ИНН'),('kpp','КПП'),('ogrn','ОГРН')] if company.get(key))
 company_contacts=''
 phones=([company['phone']] if company.get('phone') else [])+company.get('additional_phones',[])
 emails=([company['email']] if company.get('email') else [])+company.get('additional_emails',[])
 if phones:company_contacts+='<p>Телефоны: '+' · '.join(f'<a href="tel:{re.sub(r"[^+0-9]","",phone)}">{e(phone)}</a>' for phone in phones)+'</p>'
 if emails:company_contacts+='<p>Электронная почта: '+' · '.join(f'<a href="mailto:{e(email)}">{e(email)}</a>' for email in emails)+'</p>'
 if company.get('city'):company_contacts+=f'<p>Город: {e(company["city"])}</p>'
 if company.get('hours'):company_contacts+=f'<p>Режим работы: {e(company["hours"])}</p>'
 home+=f'<section class="section wrap company-summary"><h2>О компании</h2><p>Подбираем детали для дизельной техники по артикулу и данным двигателя. <a href="/about/">Как мы работаем</a>.</p><div class="company-contacts">{company_contacts}</div><a href="/contacts/" class="text-link">Контакты {icon("arrow")}</a></section>'
 page('/','Дизельные форсунки и ТНВД: каталог | СМ ТЕХНО','Форсунки, ТНВД, распылители и клапаны Bosch, Delphi, Denso, John Deere и VDO. Подбор по артикулу, цены с НДС, доставка по России.',home,{'@context':'https://schema.org','@type':'FAQPage','mainEntity':[{'@type':'Question','name':q,'acceptedAnswer':{'@type':'Answer','text':a}} for q,a in faq]},listing_items=featured[:8])
 page('/catalog/','Каталог топливной аппаратуры: цены и артикулы - СМ ТЕХНО',f'{len(P)} позиций Bosch, Delphi, Denso, John Deere и VDO: топливные форсунки, ТНВД, клапаны и распылители. Подбор запчастей с поставкой по России.',crumbs([('Каталог',None)])+'<div class="wrap page-title"><h1>Каталог запчастей</h1><p>Топливная аппаратура и компоненты двигателя. Найдите деталь по артикулу, выберите бренд или нужный узел.</p></div><section class="wrap section catalog-page">'+catalog(featured,full=True)+'</section>'+contact(),listing_items=featured)
 ARTICLE_BY_SLUG={a['slug']:a for a in ARTICLES}
 for key,(label,title,description) in CATS.items():
  items=[p for p in featured if p['category']==key]
  brands=sorted({p['brand'] for p in P if p['category']==key})
  brand_links=' · '.join(f'<a href="/brands/{next(k for k,v in BRANDS.items() if v==brand)}/">{e(brand)}</a>' for brand in brands)
  articles=[ARTICLE_BY_SLUG[slug] for slug in CATEGORY_ARTICLES[key] if slug in ARTICLE_BY_SLUG]
  reading=''.join(f'<li><a href="/articles/{a["slug"]}/">{e(a["title"])}</a></li>' for a in articles)
  pump_note='<p>Электрические и подкачивающие насосы находятся в <a href="/category/other/">разделе компонентов</a>.</p>' if key=='pumps' else ''
  targeted='<p><a href="/category/injectors/bosch/">Форсунки Bosch</a></p>' if key=='injectors' else ''
  guidance=targeted+f'<section class="wrap section"><h2>Как подобрать</h2><p>Сверьте маркировку и полный артикул, затем укажите модель двигателя и серийный номер техники. В разделе представлены бренды: {brand_links}.</p>{pump_note}<h3>Полезно при подборе</h3><ul>{reading}</ul></section>'
  page('/category/'+key+'/',title+' - каталог и подбор | СМ ТЕХНО',description,crumbs([('Каталог','/catalog/'),(label,None)])+f'<div class="wrap page-title"><h1>{title}</h1><p>{description}</p></div>'+guidance+'<section class="wrap section catalog-page">'+catalog(items,category=key,full=True)+'</section>'+contact(),listing_items=items)
 for key,brand in BRANDS.items():
  items=[p for p in featured if p['brand']==brand]
  alias,description=BRAND_COPY[key]
  category_keys=sorted({p['category'] for p in P if p['brand']==brand})
  category_links=('<a href="/category/injectors/bosch/">Форсунки Bosch</a> · ' if key=='bosch' else '')+' · '.join(f'<a href="/category/{cat}/">{e(CATS[cat][0])}</a>' for cat in category_keys)
  articles=[ARTICLE_BY_SLUG['podbor-po-artikulu']]
  if 'pumps' in category_keys:articles.insert(0,ARTICLE_BY_SLUG['tnvd-pered-zakazom'])
  elif 'nozzles' in category_keys:articles.insert(0,ARTICLE_BY_SLUG['forsunka-ili-raspylitel'])
  reading=''.join(f'<li><a href="/articles/{a["slug"]}/">{e(a["title"])}</a></li>' for a in articles)
  title=f'Запчасти {brand} ({alias}) - каталог и цены | СМ ТЕХНО'
  page('/brands/'+key+'/',title,description,crumbs([('Каталог','/catalog/'),(brand,None)])+f'<div class="wrap page-title"><h1>Запчасти {brand} ({alias})</h1><p>{description}</p><p>Разделы в каталоге: {category_links}.</p><h2>Перед заказом</h2><p>Сверьте артикул с маркировкой, укажите модель и серийный номер двигателя. Комплектность и применимость подтвердим по конкретной позиции.</p><ul>{reading}</ul></div><section class="wrap section catalog-page">'+catalog(items,full=True,brand=brand)+'</section>'+contact(),listing_items=items)
 ARTICLE_MAP={k:[a for a in ARTICLES if a['related']==k][:2] for k in CATS}
 bosch_injectors=[p for p in featured if p['category']=='injectors' and p['brand']=='Bosch']
 landing_title='Дизельные форсунки Bosch (Бош)'
 landing_description='Форсунки Common Rail и насос-форсунки Bosch: артикулы, цены и подбор по маркировке. Проверьте номер детали и данные двигателя перед заказом.'
 landing_guidance='<section class="wrap section"><h2>Как выбрать форсунку Bosch</h2><p>Начните с полного номера на корпусе. В каталоге представлены форсунки Common Rail и насос-форсунка; типы деталей не являются взаимозаменяемыми. Номера для сверки и подтверждённые характеристики приведены в карточках.</p><p>Для проверки применимости сообщите модель двигателя, серийный номер техники и артикул установленной детали. Состояние, комплектность, наличие и условия поставки подтвердим до оплаты.</p><p><a href="/brands/bosch/">Все детали Bosch</a> · <a href="/category/injectors/">Все форсунки</a> · <a href="/articles/podbor-po-artikulu/">Подбор по артикулу</a></p></section>'
 page('/category/injectors/bosch/',landing_title+' - цены и подбор | СМ ТЕХНО',landing_description,crumbs([('Каталог','/catalog/'),('Форсунки','/category/injectors/'),('Bosch',None)])+f'<div class="wrap page-title"><h1>{landing_title}</h1><p>{landing_description}</p></div>'+landing_guidance+'<section class="wrap section catalog-page">'+catalog(bosch_injectors,category='injectors',full=True,brand='Bosch')+'</section>'+contact(),listing_items=bosch_injectors)
 for p in P:
  path='/catalog/'+p['id']+'/'
  title=seo.product_title(p)
  desc=product_meta_description(p)
  schema=seo.product_schema(p)
  codes=''.join(f'<span>{e(c)}</span>' for c in p['codes'])
  related=sorted([x for x in featured if x['category']==p['category'] and x['id']!=p['id']],key=lambda x:(x['brand']!=p['brand'],not bool(x.get('image')),x['sourceRow']))[:4]
  guide_slug={'injector':'forsunka-ili-raspylitel','injector-kit':'forsunka-ili-raspylitel','unit-injector':'nasos-forsunka-i-common-rail','pump':'tnvd-pered-zakazom','nozzle':'forsunka-ili-raspylitel','seal-kit':'uplotneniya-pri-zamene-forsunki','overhaul':'spisok-zapchastey-dlya-zakaza'}.get(BUYING[p['sku']]['role'],'podbor-po-artikulu')
  if p['sku'] in ('9109-903','DZ111136','8980436870'):guide_slug='klapan-scv-ili-imv-podbor'
  second_guide='spisok-zapchastey-dlya-zakaza' if guide_slug=='podbor-po-artikulu' else 'podbor-po-artikulu'
  articles=[ARTICLE_BY_SLUG[guide_slug],ARTICLE_BY_SLUG[second_guide]]
  state=seo.availability(p)
  stock=f'<link itemprop="availability" href="https://schema.org/{state}">'+stock_label(p) if state else stock_label(p)
  if state and p.get('stockQuantity') is not None:stock+=f'<span itemprop="inventoryLevel" itemscope itemtype="https://schema.org/QuantitativeValue"><meta itemprop="value" content="{p["stockQuantity"]}"><meta itemprop="unitCode" content="H87"></span>'
  p_name=seo.product_name(p)
  technical=technical_section(p)
  record=TECHNICAL.get(p['sku'],{})
  overview=record.get('overview') or []
  overview_html=''.join(f'<p>{e(item["text"])}</p>' for item in overview) if overview else ''.join(f'<p>{e(text)}</p>' for text in description_paragraphs(p))
  overview_sources=''
  part_numbers=''
  anchors='<a href="#description">Описание</a>'+('<a href="#technical">Характеристики</a>' if record.get('facts') else '')+('<a href="#kit-contents">Состав комплекта</a>' if record.get('kit_contents') else '')+''.join(f'<a href="#technical-{e(section["id"])}">{e(section["title"])}</a>' for section in record.get('sections',[]))+'<a href="#order-details">Покупка</a>'
  content=crumbs([('Каталог','/catalog/'),(p['brand'],'/brands/'+next(k for k,v in BRANDS.items() if v==p['brand'])+'/'),(p['sku'],None)])+f'''<div class="wrap"><article itemscope itemtype="https://schema.org/Product" itemid="{e(base+path)}#product"><section class="product-detail"><div><div class="detail-photo">{picture(p,True)}</div></div><div><div class="brand-label" itemprop="brand">{e(p['brand'])}</div><h1 itemprop="name">{e(p_name)}</h1><div class="detail-sku">Артикул: <strong itemprop="sku">{e(p['sku'])}</strong><meta itemprop="mpn" content="{e(p['sku'])}"></div><div itemprop="offers" itemscope itemtype="https://schema.org/Offer" itemid="{e(base+path)}#offer"><meta itemprop="price" content="{p['price']}"><meta itemprop="priceCurrency" content="RUB"><link itemprop="url" href="{e(base+path)}"><div class="detail-price">{money(p['price'])} ₽</div>{stock}<p class="price-note">Цена с НДС.</p></div><button class="btn" data-add="{e(p['id'])}">{icon('plus')} В корзину</button> <a class="text-link" href="#selection">Проверить применимость</a><p class="purchase-benefits"><span>Оплата по счёту</span><span>Договор и документы</span><span>Доставка по России</span></p><p><a href="tel:+78124688299">+7 812 468-82-99</a> · <a href="mailto:info@cmteh.ru">info@cmteh.ru</a></p><dl class="specs"><div><dt>Бренд</dt><dd><a href="/brands/{next(k for k,v in BRANDS.items() if v==p['brand'])}/">{e(p['brand'])}</a></dd></div><div><dt>Артикул</dt><dd>{e(p['sku'])}</dd></div><div><dt>Раздел</dt><dd><a href="/category/{e(p['category'])}/">{e(CATS[p['category']][0])}</a></dd></div><div><dt>Регион продаж</dt><dd>Россия</dd></div></dl><nav class="product-anchor-nav" aria-label="Информация о товаре">{anchors}</nav></div></section><section class="product-description" id="description"><h2>О детали</h2><div itemprop="description">{overview_html}</div>{overview_sources}</section>{part_numbers}{technical}{buying_section(p)}</article>{buying_terms(p)}<section class="section product-reading"><div class="section-heading"><h2>Полезные статьи</h2></div><div class="article-grid">{''.join(article_card(a) for a in articles[:2])}</div></section><section class="section"><div class="section-heading"><h2>Другие детали в разделе</h2><a class="text-link" href="/category/{e(p['category'])}/">Весь раздел {icon('arrow')}</a></div><div class="grid">{''.join(card(x)for x in related)}</div></section></div>'''+contact(p)
  page(path,title,desc,content,schema)
 page('/articles/','Статьи о подборе дизельных запчастей | СМ ТЕХНО','Как сверить артикул, выбрать ТНВД и понять, какая деталь нужна для ремонта.',crumbs([('Статьи',None)])+'<div class="wrap page-title"><h1>Статьи о запчастях</h1><p>Короткие ответы о подборе и заказе деталей для дизельной техники.</p></div><section class="section wrap catalog-page"><div class="article-grid articles-list">'+''.join(article_card(a)for a in ARTICLES)+'</div></section>')
 for a in ARTICLES:
  article_schema={'@context':'https://schema.org','@type':'Article','headline':a['title'],'description':a['lead'],'inLanguage':'ru-RU','author':{'@type':'Organization','name':'СМ ТЕХНО'},'publisher':{'@type':'Organization','name':'СМ ТЕХНО'},'mainEntityOfPage':base+'/articles/'+a['slug']+'/',**({'datePublished':a['date']} if a.get('date') else {}),**({'dateModified':a['reviewedDate']} if a.get('reviewedDate') else {}),**({'image':{'@type':'ImageObject','url':base+a['cover'],'description':a['coverAlt']}} if a.get('cover') else {})}
  cover=(f'<figure class="article-cover"><img src="{e(a["cover"])}" alt="{e(a["coverAlt"])}" width="{int(a["coverWidth"])}" height="{int(a["coverHeight"])}" loading="eager" decoding="async"></figure>' if a.get('cover') else '')
  month_names=['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря']
  published=''
  if a.get('date'):
   from datetime import date
   pub=date.fromisoformat(a['date']);published=f'<time datetime="{e(a["date"])}">{pub.day} {month_names[pub.month-1]} {pub.year}</time>'
  elif a.get('reviewedDate'):
   from datetime import date
   reviewed=date.fromisoformat(a['reviewedDate']);published=f'<time class="article-reviewed" datetime="{e(a["reviewedDate"])}">Пересмотрено: {reviewed.day} {month_names[reviewed.month-1]} {reviewed.year}</time>'
  byline='<span class="article-byline"><a href="/about/">Материал подготовлен СМ ТЕХНО</a></span>'
  content=crumbs([('Статьи','/articles/'),(a['title'],None)])+f'''<div class="article-hero"><div class="wrap"><div class="article-meta"><span>{e(a['category'])}</span><span>{e(a['time'])} чтения</span>{published}{byline}</div><h1>{e(a['title'])}</h1><p class="lead">{e(a['lead'])}</p>{cover}</div></div><article class="wrap read-content">{article_body(a)}<aside class="read-cta"><h3>Нужна деталь?</h3><p>Найдите её в каталоге или отправьте запрос на подбор.</p><a class="btn" href="/category/{e(a['related'])}/">{e(CATS[a['related']][0])} {icon('arrow')}</a></aside></article>'''
  page('/articles/'+a['slug']+'/',a['title']+' - СМ ТЕХНО',a['lead'],content,article_schema)
 delivery=seo.commerce['company'].get('delivery_terms','')
 payment=seo.commerce['company'].get('payment_terms','')
 delivery_content='<div class="wrap page-title"><h1>Доставка и оплата</h1><p>Доставляем заказы по России.</p></div><div class="wrap read-content"><h2>Перед заказом</h2><p>Пришлите список артикулов, количество и город доставки. Менеджер подтвердит цену и наличие до выставления счёта. Срок поставки и доставки сообщим до оплаты.</p><h2>Оплата</h2><p>'+ (e(payment) if payment else 'Условия оплаты сообщим до оформления заказа. Онлайн-оплата на сайте не предусмотрена.') + '</p><h2>Доставка и самовывоз</h2><p>'+ (e(delivery) if delivery else 'Стоимость и срок доставки зависят от адреса и выбранной транспортной компании.') + '</p><h2>Получение заказа</h2><p>При получении сверьте маркировку и количество, проверьте упаковку. Если покупаете комплект, уточните его состав до оплаты.</p><h2 id="terms">Условия продажи</h2><p>Цены и сведения в каталоге приведены для ознакомления и сами по себе не являются публичной офертой. Добавление товара в корзину и отправка формы создают запрос на уточнение заказа, а не оформляют покупку. Перед выставлением счёта менеджер подтвердит цену, наличие, комплектность, срок и стоимость доставки. Условия поставки согласуются с покупателем до оплаты и указываются в договоре и счёте.</p><p><a href="/#selection" class="btn">Отправить запрос</a> <a href="/catalog/" class="btn outline">Подобрать запчасть</a></p></div>'
 page('/delivery/','Доставка и оплата запчастей | СМ ТЕХНО','Оплата по счёту, доставка по России транспортной компанией или самовывоз.',crumbs([('Доставка и оплата',None)])+delivery_content)
 company=seo.commerce['company']
 company_rows=''.join(f'<div><dt>{label}</dt><dd>{e(company[key])}</dd></div>' for key,label in [('legal_name','Юридическое наименование'),('postal_address','Юридический адрес'),('inn','ИНН'),('kpp','КПП'),('ogrn','ОГРН')] if company.get(key))
 company_contacts=''
 if company.get('phone'):
  phone=company['phone'];href=re.sub(r'[^+0-9]','',phone);company_contacts+=f'<p>Телефон: <a href="tel:{href}">{e(phone)}</a></p>'
 if company.get('email'):
  email=company['email'];company_contacts+=f'<p>Email: <a href="mailto:{e(email)}">{e(email)}</a></p>'
 for phone in company.get('additional_phones',[]):company_contacts+=f'<p>Телефон: <a href="tel:{re.sub(r"[^+0-9]","",phone)}">{e(phone)}</a></p>'
 for email in company.get('additional_emails',[]):company_contacts+=f'<p>Email: <a href="mailto:{e(email)}">{e(email)}</a></p>'
 if company.get('city'):company_contacts+=f'<p>Город: {e(company["city"])}</p>'
 if company.get('hours'):company_contacts+=f'<p>Режим работы: {e(company["hours"])}</p>'
 page('/about/','О компании СМ ТЕХНО - запчасти для дизельной техники','Подбираем детали по артикулу и данным двигателя, поставляем по России.',crumbs([('О компании',None)])+'<div class="wrap page-title"><h1>О компании СМ ТЕХНО</h1><p>Запчасти для дизельных двигателей и топливных систем.</p></div><div class="wrap read-content"><h2>Что мы поставляем</h2><p>В каталоге есть форсунки, ТНВД, распылители, клапаны, топливные насосы и ремонтные комплекты Bosch, Delphi, Denso, John Deere и VDO.</p><h2>Как подобрать деталь</h2><p>Начните с полного артикула. Если нужна проверка, пришлите модель техники, данные двигателя и серийный номер. Номера для сверки помогают найти позицию, но применимость и состав комплекта важно подтвердить перед заказом.</p><h2>Заказ и доставка</h2><p>Работаем с заказами по России. До оплаты подтвердим цену, наличие, состояние и комплектность товара, а также стоимость и срок доставки. На сайте можно собрать список деталей и отправить запрос.</p><p><a class="text-link" href="/catalog/">Каталог</a> · <a class="text-link" href="/#selection">Запросить подбор</a> · <a class="text-link" href="/delivery/">Доставка и оплата</a> · <a class="text-link" href="/contacts/">Контакты</a></p></div>')
 page('/contacts/','Контакты СМ ТЕХНО - подбор запчастей','Телефоны и почта СМ ТЕХНО. Для подбора укажите артикул и данные техники.',crumbs([('Контакты',None)])+'<div class="wrap page-title"><h1>Контакты</h1><p>Позвоните или напишите нам по вопросам подбора и заказа.</p></div><div class="wrap read-content">'+company_contacts+('<h2>Реквизиты компании</h2><dl class="specs">'+company_rows+'</dl>' if company_rows else '')+'<h2>Для подбора</h2><p>Укажите артикул и количество. Если номер неизвестен, опишите деталь и пришлите модель техники, двигателя и серийный номер.</p><p>Для расчёта доставки напишите город получения.</p></div>'+contact())
 page('/privacy/','Политика обработки персональных данных - СМ ТЕХНО','Как СМ ТЕХНО обрабатывает данные запросов на заказ и поставку запчастей.',crumbs([('Обработка данных',None)])+'<div class="wrap page-title"><h1>Политика обработки персональных данных</h1></div>'+document('PRIVACY.md'))
 page('/consent/','Согласие на обработку персональных данных - СМ ТЕХНО','Отдельное согласие на обработку запроса о заказе и поставке запчастей.',crumbs([('Согласие на обработку данных',None)])+'<div class="wrap page-title"><h1>Согласие на обработку персональных данных</h1></div>'+document('CONSENT.md'))
 page('/404/','Страница не найдена - СМ ТЕХНО','Найдите запчасть в каталоге СМ ТЕХНО.', crumbs([('Страница не найдена',None)])+'<div class="section wrap"><h1>Страница не найдена</h1><p style="margin:25px 0">Проверьте адрес или перейдите в каталог.</p><a class="btn" href="/catalog/">Открыть каталог</a></div>')
 paths.remove('/404/')
 seo.finish(paths)
 (stage/'data/catalog-built.json').write_text(json.dumps(P,ensure_ascii=False,indent=2),encoding='utf-8')
 (stage/'data/seo-catalog.json').write_text(json.dumps([{'sku':p['sku'],'path':'/catalog/'+p['id']+'/','title':seo.product_title(p),'description':product_meta_description(p),'h1':seo.product_name(p),'image_alt':seo.product_name(p) if p.get('image') else None,'paragraphs':description_paragraphs(p),'stockQuantity':p['stockQuantity'],'availability':seo.availability(p)} for p in P],ensure_ascii=False,indent=2),encoding='utf-8')
 (stage/'backend').mkdir()
 (stage/'backend/catalog.json').write_text(json.dumps([{k:p[k] for k in ['id','sku','name','brand','price']} for p in P],ensure_ascii=False,indent=2),encoding='utf-8')
 # A single dependency-free Worker includes pre-rendered pages and locally hosted assets.
 (OUT/'.openai').mkdir();shutil.copy(ROOT/'.openai/hosting.json',OUT/'.openai/hosting.json')
 assets={}
 for f in OUT.rglob('*'):
  if f.is_file():
   if '.openai' in f.relative_to(OUT).parts:continue
   key='/'+f.relative_to(OUT).as_posix();mime='text/markdown' if f.suffix.lower()=='.md' else mimetypes.guess_type(f.name)[0] or 'application/octet-stream';binary=f.suffix.lower() not in ['.html','.css','.js','.json','.xml','.txt','.svg','.md'];assets[key]={'type':mime,'binary':binary,'body':base64.b64encode(f.read_bytes()).decode() if binary else f.read_text(encoding='utf-8')}
 orders=(ROOT/'src/orders.mjs').read_text(encoding='utf-8').replace('export async function handleOrder','async function handleOrder')
 runtime=(ROOT/'src/worker-runtime.mjs').read_text(encoding='utf-8')
 worker='const ASSETS='+js(assets)+';\nconst PRODUCTS='+js(P)+';\nconst INDEXABLE='+str(indexable).lower()+';\n'+orders+'\n'+runtime
 (OUT/'server').mkdir(exist_ok=True);(OUT/'server/index.js').write_text(worker,encoding='utf-8')
 publish_files({OUT:ROOT/'dist',stage/'data/catalog-built.json':ROOT/'data/catalog-built.json',stage/'data/seo-catalog.json':ROOT/'data/seo-catalog.json',seo.state_root/'seo-state.json':ROOT/'data/seo-state.json',seo.state_root/'seo-changes.json':ROOT/'data/seo-changes.json',stage/'backend/catalog.json':ROOT/'backend/catalog.json'},journal_root=ROOT)
 print(json.dumps({'pages':len(paths)+1,'products':len(P),'photos':sum(bool(p.get('image'))for p in P),'articles':len(ARTICLES),'indexable':indexable,'workerKB':round(len(worker.encode())/1024)},ensure_ascii=False))
