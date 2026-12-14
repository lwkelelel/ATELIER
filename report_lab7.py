import json, math, statistics as st, zipfile, html
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image, Preformatted

root=Path('lab7-results')
d=json.loads((root/'raw.json').read_text())
initial=d['initial']
all_samples=d['all']['samples']
inputs=d['all']['inputs']
frames=d['frames']
control=[e for e in all_samples['longtask'] if e['duration']>=295]
tasks=[e for e in all_samples['longtask'] if e not in control]
paint={e['name']:e['startTime'] for e in initial['paint']}
fcp=paint['first-contentful-paint']
tti=fcp
for e in initial['longtask']:
    if e['startTime']-tti>=5000: break
    tti=max(tti,e['startTime']+e['duration'])
tbt=sum(max(0,min(tti,e['startTime']+e['duration'])-max(fcp,e['startTime'])-50)
        for e in initial['longtask'])
cls=window=0
first=previous=None
for e in all_samples['layout-shift']:
    if e['hadRecentInput']: continue
    t=e['startTime']
    if previous is None or t-previous>1000 or t-first>5000:
        first=t
        window=0
    window+=e['value']
    cls=max(cls,window)
    previous=t
interactions={}
for e in all_samples['event']:
    i=e.get('interactionId')
    if i:
        interactions[i]=max(interactions.get(i,0),e['duration'])
# The final labelled click is the artificial 300 ms task.
if control:
    interactions={i:v for i,v in interactions.items() if v<295}
values=sorted(interactions.values())
p75=values[math.ceil(.75*len(values))-1] if values else None
fps=1000/st.mean(frames)
jank=100*sum(f>16.7 for f in frames)/len(frames)
coverage=d['coverage']
covered=sum(r['end']-r['start'] for e in coverage for r in e['ranges'])
total=sum(e['length'] for e in coverage)
unused=100*(1-covered/total)
dur=d['structure']['durations']
tokens=100*sum(any(abs(v-t)<.01 for t in (150,250,400)) for v in dur)/len(dur)
touch=d['touch']
gestures=sum(y>=80 for y in touch['swipes'])
scrolls=sum(y>0 for y in touch.get('scrollPositions',[]))
mem=d['memory']
delta=(mem[-1]-mem[0])/1024
trace=d['trace']
fmt=lambda n,k=1:f'{n:.{k}f}'.replace('.',',')
def metric(name,v,threshold,status,tool,rec):
    return (name,v,threshold,status,tool,rec)
def upper(v,a,b): return 'Good' if v<=a else ('Needs work' if v<=b else 'Poor')
rows=[
metric('First Paint',fmt(paint['first-paint'])+' мс','Нет','—','Paint Timing','Повторить на холодном старте.'),
metric('FCP',fmt(fcp)+' мс','≤ 1 800 мс',upper(fcp,1800,3000),'Paint Timing','Сократить критический CSS.'),
metric('LCP',fmt(initial['largest-contentful-paint'][-1]['startTime'])+' мс','≤ 2 500 мс',upper(initial['largest-contentful-paint'][-1]['startTime'],2500,4000),'LCP Observer','Подавать адаптивное изображение первой карточки.'),
metric('TTI',fmt(tti)+' мс','≤ 3 900 мс',upper(tti,3900,7300),'Long Tasks, окно 5 с','Оставить вторичные операции на время простоя.'),
metric('TBT',fmt(tbt)+' мс','≤ 200 мс',upper(tbt,200,600),'Long Tasks','Разбивать синхронные операции.'),
metric('CLS',fmt(cls,4),'≤ 0,1',upper(cls,.1,.25),'Layout Instability','Зарезервировать место под каталог до загрузки.'),
metric('INP (p75 задания)',f'{p75} мс; n={len(values)}' if values else 'Нет выборки','≤ 200 мс',upper(p75,200,500) if values else '—','Event Timing','Расширить набор взаимодействий.'),
metric('FPS',fmt(fps),'Цель 60; мин. 30','Good' if fps>=59 else ('Needs work' if fps>=30 else 'Poor'),'requestAnimationFrame','Проверить прокрутку на слабом устройстве.'),
metric('Long Tasks',f'{len(tasks)} / {fmt(sum(e["duration"] for e in tasks))} мс','Минимум','Good' if not tasks else 'Needs work','Long Tasks Observer','Выносить тяжёлые вычисления из обработчиков.'),
metric('Scroll jank',fmt(jank)+' %','≈ 0 %',upper(jank,1,10),'Интервалы rAF > 16,7 мс','Проверить частоту экрана и анализировать выбросы.'),
metric('Input latency',fmt(max(inputs['input']))+' мс','≤ 100 мс',upper(max(inputs['input']),100,200),'input → rAF, максимум','Уменьшить объём перерисовки при вводе.'),
metric('Pointer latency',fmt(max(inputs['pointerdown']))+' мс','≤ 100 мс',upper(max(inputs['pointerdown']),100,200),'pointerdown → rAF','Повторить на физическом тач-устройстве.'),
metric('Click response',fmt(inputs['click'][0])+' мс','≤ 100 мс',upper(inputs['click'][0],100,200),'click → rAF','Добавить выборку кликов по карточкам.'),
metric('Hover response',fmt(max(inputs['pointerover']))+' мс','≤ 50 мс',upper(max(inputs['pointerover']),50,100),'pointerover → rAF','Проверить визуальный эффект в записи кадров.'),
metric('Длительности анимаций',f'{fmt(tokens,0)} %; {fmt(dur[0],0)} мс','100 %','Good' if tokens==100 else 'Poor','Computed Style','Привести переходы к токену 250 мс.'),
metric('Точность свайпов',f'{gestures}/10; прокрутка {scrolls}/10','≈ 100 %','Good' if gestures==scrolls==10 else 'Needs work','Pixel 7, CDP Touch','Проверить направления и drag на физическом устройстве.'),
metric('Double-tap zoom',f'{touch["scale"]} → {touch["after"]}; auto','touch-action и viewport','Needs work','Computed Style + visualViewport','Добавить touch-action: manipulation на контролы.'),
]
bundle={e['name'].split('/')[-1].split('?')[0]:e['decodedBodySize'] for e in d['bundle']}
rows += [
metric('Bundle size',f'{bundle["script.js"]:,} Б JS + {bundle["style.css"]:,} Б CSS'.replace(',',' '),'Нет','—','Resource Timing','Разбить общие ресурсы по страницам.'),
metric('DOM size',str(d['structure']['dom']),'≤ 1 500',upper(d['structure']['dom'],1500,3000),'DOM, элементы','Проверить рост DOM при расширении каталога.'),
metric('DOM depth',str(d['structure']['depth']),'≤ 32',upper(d['structure']['depth'],32,64),'DOM, от html','Избегать лишних обёрток.'),
metric('CSS specificity max','1-0-1','≤ 0-1-0','Poor','CSSOM; #scenarioSteps li','Заменить ID-селекторы на классы.'),
metric('Unused CSS',fmt(unused)+' %','≤ 20 %',upper(unused,20,40),'Chromium CSS Coverage','Выделить стили каталога в отдельный файл.'),
metric('Memory footprint',' → '.join(fmt(v/1048576,3) for v in mem)+' МиБ','Без устойчивого роста','Needs work' if delta>0 else 'Good','performance.memory, 5 с','Проверить длинный цикл и сборку мусора.'),
metric('Repaint / reflow',f'{trace["paint"]} / {trace["layout"]}','Минимум','Needs work' if trace['layout'] else 'Good','CDP trace Paint / Layout','Найти источники Layout и зоны Paint.'),
]
font=Path('C:/Windows/Fonts')
for name,file in [('Text','times.ttf'),('Bold','timesbd.ttf'),('Mono','consola.ttf')]:
    pdfmetrics.registerFont(TTFont(name,str(font/file)))
body=ParagraphStyle('body',fontName='Text',fontSize=12,leading=16,spaceAfter=10)
heading=ParagraphStyle('heading',parent=body,fontName='Bold',fontSize=16,leading=19,spaceAfter=13)
center=ParagraphStyle('center',parent=body,alignment=1)
right=ParagraphStyle('right',parent=body,alignment=2)
cell=ParagraphStyle('cell',parent=body,fontSize=9,leading=10.5,spaceAfter=0)
header=ParagraphStyle('header',parent=cell,fontName='Bold',textColor=colors.white)
mono=ParagraphStyle('mono',fontName='Mono',fontSize=9,leading=12,spaceAfter=10)
flow=[]
def p(text,style=body): flow.append(Paragraph(html.escape(text),style))
def page(title): flow.append(PageBreak());p(title,heading)
def table(part):
    h=('Метрика','Значение','Порог','Статус','Инструмент','Рекомендация')
    data=[[Paragraph(html.escape(t),header) for t in h]]
    data += [[Paragraph(html.escape(t),cell) for t in row] for row in part]
    t=Table(data,colWidths=[75,84,66,58,86,142],repeatRows=1)
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#283648')),
                           ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eef1f4')]),
                           ('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),6),
                           ('TOPPADDING',(0,0),(-1,-1),6)]))
    flow.append(t)
p('Министерство науки и высшего образования Российской Федерации',center)
p('Федеральное государственное бюджетное образовательное учреждение высшего образования «Уфимский университет науки и технологий»',center)
p('Кафедра ТК',center)
flow.append(Spacer(1,130))
p('Отчёт по лабораторной работе №7',center)
p('По дисциплине «Проектирование человеко-машинного интерфейса»',center)
p('Измерение метрик производительности рендеринга, интерактивности и ресурсной стоимости пользовательского интерфейса',center)
flow.append(Spacer(1,75))
p('Выполнила студентка группы ИВТ-ПО-302Б<br/>Ахметова М.Ф.<br/>Проверил: доцент кафедры ТК<br/>Насыров Р.В.'.replace('<br/>','\n').split('\n')[0],right)
for line in ['Ахметова М.Ф.','Проверил: доцент кафедры ТК','Насыров Р.В.']:p(line,right)
flow.append(Spacer(1,92))
p('Уфа — 2026',center)
page('Цель и условия измерений')
p('Цель работы — измерить скорость отрисовки и отклика интерфейса, проверить поведение при вводе и оценить стоимость страницы по объёму ресурсов, DOM и работе главного потока.')
p(f'Полигон — каталог одежды ATELIER (/catalog), локальный Flask. Измерения выполнены в Edge {d["browser"]} (Chromium), область просмотра 1365 × 768, без искусственного ограничения сети и CPU. Для сенсорного ввода использован профиль Pixel 7. Прогон выполнен 30 ноября 2026 г.')
p('Последовательность: открыть каталог, дождаться карточек, снять четыре замера памяти через 5 с, ввести «Платье», очистить поиск, навести курсор на карточку, переключить категорию и прокрутить страницу. Для трассы отдельно записана прокрутка колёсиком. На мобильном профиле выполнены десять свайпов вверх и двойное касание.')
p('Отдельный контроль — запуск синхронной задачи на 300 мс по кнопке, добавленной измерительным скриптом. '+ (f'Наблюдатель зарегистрировал длительность {fmt(control[-1]["duration"])} мс.' if control else 'Для контрольной задачи запись Long Tasks не получена.'))
flow.append(Image(str(root/'catalog.png'),width=510,height=287))
p('Рисунок 1 — Каталог ATELIER в настольном прогоне',center)
page('Сводная таблица')
table(rows[:10])
flow.append(Spacer(1,12))
p('Пороги Good взяты из задания. Для метрик с одним числовым порогом границы Poor в таблице заданы для этого отчёта. Знак «—» означает, что для числового результата порог не указан. Статусы для памяти, трассы и количества длинных задач отражают наблюдения за отдельным прогоном.')
p('TTI — начало первого интервала длительностью 5 с без длинных задач после FCP. TBT — сумма частей времени задач в этом интервале анализа от FCP до TTI сверх 50 мс. CLS рассчитан по максимальному окну сдвигов без недавнего ввода. p75 рассчитан по зарегистрированным взаимодействиям согласно заданию. Event Timing отфильтровал события короче настроенного порога 16 мс.')
page('Сводная таблица (продолжение)')
table(rows[10:])
flow.append(Spacer(1,10))
p(f'Время до rAF — приближение к появлению следующего кадра. Рост кучи составил {fmt(delta)} КиБ за 15 с. По четырём точкам нельзя диагностировать утечку. CSS Coverage относится к действиям в настольном прогоне. Paint и Layout — количество записей в трассе, одна отрисовка кадра может включать несколько событий Paint.')
page('Код измерений')
flow.append(Preformatted("""new PerformanceObserver(list => {
  samples[type].push(...list.getEntries().map(entry => ({
    ...entry.toJSON(), interactionId: entry.interactionId
  })));
}).observe({type, buffered: true,
  ...(type === 'event' ? {durationThreshold: 16} : {})});""",mono))
p('Рисунок 2 — Подписка на записи браузерных метрик',center)
flow.append(Preformatted("""const start = performance.now();
requestAnimationFrame(() =>
  (inputs[event.type] ??= []).push(performance.now() - start)
);
// При прокрутке на каждом кадре сохраняется интервал:
if (previous !== undefined) intervals.push(now - previous);""",mono))
p('Рисунок 3 — Измерение времени до кадра и межкадровых интервалов',center)
flow.append(Preformatted("""await page.coverage.startCSSCoverage({resetOnNavigation: false});
// Навигация, ввод, фильтрация, наведение, прокрутка.
const coverage = await page.coverage.stopCSSCoverage();
await cdp.send('Tracing.start', {categories: 'devtools.timeline'});""",mono))
p('Рисунок 4 — Сбор Coverage и трассы через интерфейс Chromium',center)
p('Coverage и Performance сняты программно. Исходные диапазоны использования CSS, замеры и трасса событий приложены в архиве. Трассу trace.json можно загрузить в Performance. Скриншоты панелей DevTools и режим Paint flashing в этот прогон не вошли.')
flow.append(Image(str(root/'mobile.png'),width=108,height=240))
p('Рисунок 5 — Каталог в эмуляции Pixel 7',center)
page('Выводы и план оптимизации')
p(f'В локальном прогоне содержимое появилось через {fmt(fcp)} мс. CLS составил {fmt(cls,4)}, а доля интервалов прокрутки выше 16,7 мс — {fmt(jank)} %. В обследованном сценарии каталог использовал {fmt(100-unused)} % общего файла стилей. Измерения характеризуют один лабораторный прогон.')
for i,t in enumerate([
'Вынести стили складских, менеджерских и других страниц из ресурсов каталога; повторить Coverage на тех же действиях.',
'Переписать селекторы с ID на классы и повторить аудит специфичности CSS.',
'Зарезервировать высоту зоны каталога на время запроса товаров и размеры изображений; повторить измерение CLS.',
'Заменить переходы 200 мс на согласованный токен 250 мс; повторить аудит computed styles.',
'Добавить touch-action: manipulation на нужные элементы с сохранением масштабирования жестом pinch; проверить двойное касание на телефоне.',
'Разобрать события Layout в трассе и проверить, изменится ли их количество после группировки обновлений DOM.',
'Повторить серию прогонов на разных устройствах, отдельно измерив холодное открытие и память после многократной фильтрации.'
],1):p(f'{i}. {t}')
page('Ответы на контрольные вопросы')
for i,t in enumerate([
'FCP — наблюдаемое появление первого контента. TTI выводится из заданной продолжительности периода без длинных задач, поэтому зависит от эвристики.',
'Длинные задачи занимают главный поток. Их части сверх 50 мс увеличивают TBT до TTI, а задачи во время скролла могут задерживать кадры.',
'FID измерял ожидание начала обработки первого ввода. INP учитывает ожидание, обработку и подготовку следующего кадра по взаимодействиям за время просмотра. Процентиль p75 в этой работе — учебная агрегация.',
'FPS — 1000, делённое на средний интервал rAF в миллисекундах. Scroll jank — доля интервалов прокрутки, превысивших 16,7 мс.',
'Viewport задаёт масштаб и размеры видимой области. touch-action: manipulation разрешает панорамирование и pinch-zoom, подавляя двойное касание для масштабирования на выбранной области.',
'Coverage за один сценарий может недооценить объём использования стилей. Другие маршруты, разрешения экрана, состояния и интеракции могут задействовать правила, помеченные в прогоне как неиспользованные.',
'Layout пересчитывает геометрию элементов и может потребовать последующей перерисовки. Paint обновляет изображение. Чтение размеров сразу после записи стилей может вызвать принудительный Layout внутри длинной задачи.',
'FCP, LCP, CLS, INP и пользовательские метки собирают в RUM. Воспроизводимый стресс-тест, Coverage и разбор событий Paint/Layout удобнее выполнять в лаборатории.'
],1):p(f'{i}. {t}')
def number(canvas,doc):
    if doc.page>1:
        canvas.setFont('Text',10)
        canvas.drawCentredString(A4[0]/2,23,str(doc.page))
pdf=Path('Отчет7 Ахметова М.Ф..pdf')
SimpleDocTemplate(str(pdf),pagesize=A4,leftMargin=36,rightMargin=36,topMargin=38,bottomMargin=39,
                  title='Лабораторная работа №7 — ATELIER',author='Ахметова М.Ф.').build(flow,onLaterPages=number)
with zipfile.ZipFile('Лабораторная 7 — замеры ATELIER.zip','w',zipfile.ZIP_DEFLATED) as z:
    for file in [Path('measure_lab7.cjs'),Path('report_lab7.py'),Path('README_lab7.txt'),*root.glob('*')]:
        z.write(file,file.as_posix())

