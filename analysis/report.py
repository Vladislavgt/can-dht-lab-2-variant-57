from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
import pandas as pd

from analysis.statistics import ALGORITHMS
from simulator.churn import SCENARIOS, failure_count


CASE = {"stable": "Стабильная", "churn": "Churn", "mass": "Массовый отказ"}
ALG = {"can": "CAN", "ping_pong": "ping-pong"}
MEASURES = ("mean", "sd", "median", "min", "max", "p95")
HEADERS = ("Сред.", "Ст. откл.", "Мед.", "Мин.", "Макс.", "P95")
STUDENT = "Охота Владислав Александрович"
GROUP = "БПМ-23-ПО-3"
REPOSITORY = "https://github.com/Vladislavgt/can-dht-lab-2-variant-57"


def number(value, digits=2):
    if pd.isna(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")


def label_rows(frame, scenario, algorithm):
    return frame.loc[(frame.scenario == scenario) & (frame.algorithm == algorithm)]


def element(tag, **attributes):
    node = OxmlElement(f"w:{tag}")
    for name, value in attributes.items():
        node.set(qn(f"w:{name}"), str(value))
    return node


def document():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.9)
    section.bottom_margin = Cm(1.9)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.footer_distance = Cm(0.9)
    section.different_first_page_header_footer = True
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Caption", "Footer"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor.from_string("000000")
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{attr}"), None)
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            fonts.set(qn(f"w:{attr}"), "Times New Roman")
    normal = doc.styles["Normal"]
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 1.10
    normal.paragraph_format.space_after = Pt(6)
    title = doc.styles["Title"]
    title.font.size = Pt(22)
    title.font.bold = True
    for border in title.element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    for name, size in (("Heading 1", 16), ("Heading 2", 13)):
        style = doc.styles[name]
        style.font.size = Pt(size)
        style.paragraph_format.space_before = Pt(12)
        style.paragraph_format.space_after = Pt(5)
    doc.styles["Caption"].font.size = Pt(10)
    doc.styles["Caption"].font.italic = False
    doc.styles["Caption"].paragraph_format.space_before = Pt(3)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer._p.append(element("fldSimple", instr="PAGE"))

    doc.core_properties.title = "Распределённый поиск, DHT. Вариант 57"
    doc.core_properties.author = STUDENT
    doc.core_properties.subject = "Экспериментальное сравнение CAN и ping-pong"
    return doc


def centered(doc, text, style=None, before=0):
    paragraph = doc.add_paragraph(text, style)
    paragraph.paragraph_format.space_before = Pt(before)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return paragraph


def chapter(doc, title):
    doc.add_page_break()
    doc.add_heading(title, level=1)


def paragraphs(doc, *content):
    for text in content:
        doc.add_paragraph(text)


def grid(doc, headers, rows, widths, numeric_from=2, font_size=10):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = False
    for col, width in zip(table.columns, widths):
        col.width = Cm(width)
    table._tbl.tblPr.append(element("tblBorders"))
    borders = table._tbl.tblPr[-1]
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(element(side, val="single", sz=4, color="D4D4D4"))
    for index, values in enumerate((headers, *rows)):
        row = table.rows[0] if index == 0 else table.add_row()
        row._tr.get_or_add_trPr().append(element("cantSplit"))
        if index == 0:
            row._tr.get_or_add_trPr().append(element("tblHeader"))
        for col, (cell, value, width) in enumerate(zip(row.cells, values, widths)):
            cell.width = Cm(width)
            cell._tc.get_or_add_tcPr().append(element("shd", fill=(
                "E7EDF2" if index == 0 else "F6F8F9" if index % 2 == 0 else "FFFFFF"
            )))
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_before = Pt(2)
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.paragraph_format.line_spacing = 1.0
            paragraph.paragraph_format.keep_with_next = index == 0
            if col >= numeric_from:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            run = paragraph.add_run(str(value))
            run.font.name = "Times New Roman"
            run.font.size = Pt(font_size)
            run.bold = index == 0


def figure(doc, path, caption):
    picture = doc.add_paragraph()
    picture.paragraph_format.keep_with_next = True
    picture.paragraph_format.space_after = Pt(0)
    picture.alignment = WD_ALIGN_PARAGRAPH.CENTER
    picture.add_run().add_picture(str(path), width=Cm(17))
    centered(doc, caption, "Caption")


def hyperlink(paragraph, label, url):
    relation = paragraph.part.relate_to(
        url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True
    )
    link = element("hyperlink")
    link.set(qn("r:id"), relation)
    run = element("r")
    props = element("rPr")
    props.append(element("color", val="234E6E"))
    props.append(element("u", val="single"))
    run.append(props)
    text = element("t")
    text.text = label
    run.append(text)
    link.append(run)
    paragraph._p.append(link)


def cover(doc, config, nodes, down):
    centered(doc, "МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ\n"
                  "РОССИЙСКОЙ ФЕДЕРАЦИИ")
    centered(doc, "Федеральное государственное автономное образовательное\n"
                  "учреждение высшего образования")
    university = centered(doc, "Национальный исследовательский технологический\n"
                               "университет «МИСИС»")
    university.runs[0].bold = True
    university.runs[0].font.size = Pt(14)
    border = element("pBdr")
    border.append(element("bottom", val="double", sz=6, space=7, color="000000"))
    university._p.get_or_add_pPr().append(border)

    division = doc.add_paragraph("Институт компьютерных наук\n"
                                 "Кафедра инженерной кибернетики\n"
                                 "01.03.04 «Прикладная математика»")
    division.paragraph_format.space_before = Pt(27)
    title = centered(doc, "ОТЧЁТ ПО ЛАБОРАТОРНОЙ РАБОТЕ № 2", "Title", before=43)
    title.runs[0].font.size = Pt(18)
    topic = centered(doc, "«Распределённый поиск, DHT»")
    topic.runs[0].bold = True
    topic.runs[0].font.size = Pt(16)
    centered(doc, "Вариант № 57. Сравнение CAN и ping-pong")

    centered(doc, f"{number(nodes, 0)} узлов, тор {config['columns']} × {config['rows']}",
             before=22)
    centered(doc, f"Доля отказов 5 %, массовое отключение {down} узлов")
    centered(doc, f"Моделирование {number(config['duration_s'], 0)} с, отказ в момент "
                  f"{number(config['mass_at_s'], 0)} с")
    centered(doc, f"{number(config['requests'], 0)} запросов на алгоритм в одном прогоне")

    about = doc.add_paragraph(f"Выполнил студент группы {GROUP}\n{STUDENT}\n"
                              "Проверил ____________________")
    about.paragraph_format.space_before = Pt(37)
    about.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    repository = centered(doc, "Репозиторий GitHub", before=33)
    repository.paragraph_format.keep_with_next = True
    hyperlink(centered(doc, ""), REPOSITORY, REPOSITORY)
    city = centered(doc, "Москва 2026", before=47)
    city.runs[0].bold = True


def build_report(results: Path, destination: Path, config):
    root = results / "summary"
    stats = pd.read_csv(root / "descriptive.csv")
    runs = pd.read_csv(root / "runs.csv")
    recovery = pd.read_csv(root / "recovery.csv")
    paired = pd.read_csv(root / "paired_success.csv")
    times = pd.read_csv(root / "timeseries.csv")
    plots = results / "plots"
    seeds = sorted(runs.seed.unique())
    nodes = config["columns"] * config["rows"]
    down = failure_count(nodes, config["failure_fraction"])
    count = int(runs.requests.sum())
    if set(runs.scenario) != set(SCENARIOS) or len(runs) != 6 * len(seeds):
        raise ValueError("The complete report requires all three scenarios for each seed")

    def calc(case, algorithm, metric, scope="successful_lookups"):
        selection = label_rows(stats, case, algorithm)
        return selection.loc[(selection.metric == metric) & (selection.scope == scope)].iloc[0]

    def value(case, algorithm, metric, digits=2):
        return number(calc(case, algorithm, metric)["mean"], digits)

    def rate(case, algorithm):
        part = label_rows(runs, case, algorithm)
        return 100 * part.successes.sum() / part.requests.sum()

    def support(case, algorithm):
        part = label_rows(runs, case, algorithm)
        return part.service_messages.sum() / part.active_node_seconds.sum()

    doc = document()
    cover(doc, config, nodes, down)

    chapter(doc, "1. Введение")
    paragraphs(doc,
        "Цель работы — измерить, как геометрическая маршрутизация CAN и последовательный "
        "поиск ping-pong ведут себя на одной сети в стабильном режиме, при churn и после "
        "одновременного отключения части узлов.",
        "Задачи работы — реализовать оба способа поиска, провести парные прогоны, измерить "
        "характеристики поисковых запросов и оценить доступность и восстановление сети "
        "при одинаковой нагрузке.")
    doc.add_heading("2. Теоретические основы", level=1)
    doc.add_heading("Content Addressable Network", level=2)
    paragraphs(doc,
        "DHT распределяет хранение пар «ключ — значение» между участниками сети. В CAN хеш "
        "преобразует ключ в точку виртуального многомерного тора. Узел хранит данные своей "
        "зоны и сведения о смежных зонах. На каждом шаге запрос передаётся по локальной "
        "таблице к области, ближайшей к целевой точке [1, § 2.1].",
        "В модели координаты получаются из двух 53-битных частей SHA-256 [2]. "
        "Полуоткрытые прямоугольники однозначно задают принадлежность точки. Для сравнения "
        "центров зон используется тороидальное расстояние Манхэттена. По каждой оси "
        "берётся минимум прямого расстояния и расстояния через границу.",
        "В стабильной сети обход короткого пути по каждой оси даёт ориентир 19,74 хопа "
        "для равномерных источников и владельцев в сетке 29 × 50. При препятствии CAN "
        "сначала пробует геометрически предпочтительного соседа, затем другие локальные "
        "кандидаты. Поиск может отступить на предыдущий узел и продолжиться оттуда.")
    doc.add_heading("Базовый алгоритм ping-pong", level=2)
    paragraphs(doc,
        "В методических указаниях ping-pong назван базовым алгоритмом без точной процедуры "
        "обхода [4]. Реализован последовательный рандомизированный поиск в глубину. Узел "
        "перемешивает соседей и передаёт запрос ещё не посещённому участнику. После исчерпания "
        "ветви запрос возвращается по ребру к предыдущему узлу.",
        "Ping-pong проверяет наличие ключа на текущем узле и выбирает следующий переход по "
        "идентификаторам соседей. CAN дополнительно использует координаты зоны. Для обоих "
        "алгоритмов найденное значение передаётся назад по текущей цепочке поиска.")

    chapter(doc, "3. Симулятор и методика эксперимента")
    paragraphs(doc,
        f"NetworkX строит связный неориентированный тор из {number(nodes, 0)} узлов и "
        f"{number(2 * nodes, 0)} рёбер [3]. Узел хранит ID, координаты и границы зоны, "
        "таблицу соседей, временную историю активности и локальные значения. Начальное "
        "размещение создаёт 5 800 ключей. На каждом ребре в обе стороны действует одна "
        "задержка, равномерно выбранная из целых значений 4–12 мс.",
        "Опрос соседа происходит каждые 20 с со сдвигом фазы по ID. Подтверждение передаётся "
        "обратным пакетом. При отсутствии подтверждения запись исключается из доступных "
        "маршрутов через 32 мс. Это дольше максимального времени успешного обмена в 24 мс. "
        "Следующее подтверждение возвращает запись в таблицу доступных маршрутов.",
        "У каждого ключа есть основной владелец и резерв у каждого из четырёх его соседей. "
        "После обнаружения отказа сосед вправе обслуживать свою копию. При возвращении "
        "владелец сразу обслуживает данные, а сосед прекращает замещение после подтверждения. "
        "При временном перекрытии оба возвращают одно и то же неизменяемое значение.",
        f"Три сценария по {number(config['duration_s'], 0)} с используют seed "
        f"{', '.join(map(str, seeds))}. Стабильная сеть имеет {number(nodes, 0)} активных узлов. "
        f"В churn постоянно отключены {down} узла. Случайные ротации дают около 420 с "
        "среднего времени активности при фоновых отказах. На 450, 900 и 1 350 с одновременно "
        "заменяются 18 неактивных участников. При массовом отказе 73 узла уходят в 900 с "
        "и возвращаются в течение интервала 1 200–1 320 с.",
        f"На один алгоритм и seed приходится {number(config['requests'], 0)} запросов. "
        "Времена запуска и ключи равномерны, источник выбирается среди активных узлов. "
        f"В каждой паре алгоритмы используют один граф и один список запросов. Всего "
        f"выполнено {number(count, 0)} поисков. Дедлайн 2 500 мс даёт CAN запас для обхода "
        "и ограничивает стоимость последовательного поиска.",
        "Файл configs/variant_57.json хранит топологию, seed, расписание событий, "
        "интервалы обслуживания, тайм-ауты и настройки восстановления. "
        "Команды main.py run, main.py analyze и main.py report последовательно "
        "создают сырые журналы, сводки с графиками и этот отчёт.")
    doc.add_heading("Правила измерения", level=2)
    paragraphs(doc,
        "Хопы считаются по доставленным пересылкам поисковой фазы, включая возвраты по "
        "рёбрам при обходе. Сообщения включают попытки передачи и обратную доставку результата. "
        "Задержка включает оба направления и измеряется в модельном времени. Эти три "
        "метрики в основном сравнении рассчитаны по успешным запросам.",
        "Служебный трафик считается как число отправленных heartbeat и ACK, делённое "
        "на точное суммарное время активности узлов. Восстановление подтверждают два "
        "последовательных 30-секундных окна по времени старта запросов. В каждом доля "
        "успеха должна быть не ниже уровня за предыдущие 120 с минус 2 процентных "
        "пункта. Отсчёт ведётся до конца второго окна. При отсутствии подтверждения "
        "эпизод помечается как ненаблюдённое восстановление.")

    chapter(doc, "4. Результаты поиска")
    lookup_rows = []
    for case in SCENARIOS:
        for alg in ALGORITHMS:
            for index, (metric, description) in enumerate((
                ("hops", "Хопы"), ("latency_ms", "Задержка, мс"), ("messages", "Сообщения")
            )):
                sample = calc(case, alg, metric)
                title = f"{CASE[case]} / {ALG[alg]}" if index == 0 else ""
                lookup_rows.append((title, description, *(number(sample[key], 1) for key in MEASURES)))
    grid(doc, ("Сеть / алгоритм", "Метрика", *HEADERS), lookup_rows,
         (4.25, 2.6, 1.65, 1.7, 1.65, 1.65, 1.7, 1.8))
    paragraphs(doc,
        "Таблица 1. Статистика успешных запросов по трём seed. Стандартное отклонение "
        "выборочное, P95 — 95-й перцентиль. Число успешных запросов для каждой строки "
        "указано в таблице 2.",
        "В стабильной сети оба алгоритма держат по 4 записи на узел. Среднее, медиана, "
        "минимум, максимум и P95 равны 4, стандартное отклонение равно 0. CAN хранит "
        "ID и четыре границы зоны. При схеме uint32 + 4 × float64 это 144 байта на "
        "таблицу из четырёх записей. Ping-pong использует четыре ID, 16 байт. "
        "Эти размеры описывают логические поля таблицы.",
        "Статистика всех попыток, включая дедлайны и сбои на обратном пути, доступна в "
        "results/summary/descriptive.csv. Она показывает стоимость завершившихся "
        "неудачей попыток, которые не входят в таблицу 1.")

    chapter(doc, "5. Успешность, обслуживание и восстановление")
    run_table = []
    for case in SCENARIOS:
        for alg in ALGORITHMS:
            part = label_rows(runs, case, alg)
            run_table.append((
                CASE[case], ALG[alg], number(part.requests.sum(), 0),
                number(part.successes.sum(), 0), number(rate(case, alg), 2),
                number(part.deadline.sum(), 0), number(support(case, alg), 4),
            ))
    grid(doc, ("Сеть", "Алгоритм", "Запросы", "Успехи", "Успех, %", "Дедлайны", "Служ. трафик"),
         run_table, (3.15, 2.05, 2.15, 2.15, 2.2, 2.35, 2.95))
    paragraphs(doc, "Таблица 2. Служебный трафик выражен в сообщениях на активный узел в секунду. "
        "Оба алгоритма используют общую службу соседства и резервирования.")
    eps_table = []
    for case in ("churn", "mass"):
        for alg in ALGORITHMS:
            events = label_rows(recovery, case, alg)
            row = calc(case, alg, "recovery_s", "observed_episodes")
            eps_table.append((CASE[case], ALG[alg], f"{int(events.recovered.sum())}/{len(events)}",
                              *(number(row[key], 1) for key in MEASURES)))
    grid(doc, ("Сеть", "Алгоритм", "Подтв.", *HEADERS), eps_table,
         (3.12, 2.02, 1.64, 1.65, 1.77, 1.65, 1.65, 1.7, 1.8))
    paragraphs(doc, "Таблица 3. Время восстановления в секундах. «Подтв.» — число эпизодов, "
        "в которых достигнут критерий, из всех наблюдавшихся. Минимум 60 с задан двумя окнами.")
    doc.add_heading("Сравнение на одинаковых запросах", level=2)
    pairs = paired.groupby("scenario")[["both_ok", "can_only", "ping_only", "neither"]].sum()
    grid(doc, ("Сеть", "Оба", "Только CAN", "Только ping-pong", "Оба без успеха"),
         [(CASE[case], *(number(field, 0) for field in pairs.loc[case])) for case in SCENARIOS],
         (3.45, 2.55, 3.2, 3.65, 4.15), numeric_from=1)
    paragraphs(doc, "Таблица 4. Парные исходы показывают, в скольких случаях разный способ "
        "маршрутизации меняет результат при неизменных источнике, ключе и времени старта.")

    chapter(doc, "6. Эксперимент 1. Стабильная сеть")
    figure(doc, plots / "time_stable.png",
           "Рисунок 1. Средние значения по seed и диапазон между прогонами по 30-секундным окнам.")
    stable_hop = value("stable", "can", "hops")
    ratio = (calc("stable", "ping_pong", "latency_ms")["mean"]
             / calc("stable", "can", "latency_ms")["mean"])
    paragraphs(doc,
        f"CAN нашёл 100 % ключей и прошёл в среднем {stable_hop} хопа. Это близко "
        "к ожидаемым 19,74 хопа на торе. Геометрия позволяет сокращать расстояние "
        "к владельцу на каждом обычном шаге. Средняя задержка успешного CAN-поиска "
        f"оказалась в {number(ratio, 1)} раза ниже, чем у ping-pong.",
        f"У ping-pong успешны {number(rate('stable', 'ping_pong'))} % запросов. "
        "Остальные достигают дедлайна 2,5 с. Даже при полной связности сети обход "
        "не успевает проверить большинство узлов. Метрики успешных запросов учитывают "
        "преимущественно те случаи, когда владелец встретился достаточно рано.",
        "Служебный фон постоянен. На каждый из четырёх запросов heartbeat за 20 секунд "
        "приходит один ACK, что даёт 0,4 сообщения на активный узел в секунду.")

    chapter(doc, "7. Эксперимент 2. Динамические отказы")
    figure(doc, plots / "time_churn.png",
           "Рисунок 2. Вертикальные линии отмечают три групповые замены неактивных узлов.")
    churn_events = label_rows(recovery, "churn", "can")
    paragraphs(doc,
        f"Доступны {number(nodes - down, 0)} узлов, состав активной группы постоянно меняется. "
        f"Успешность CAN составляет {number(rate('churn', 'can'))} %, а среднее число "
        f"хопов среди успешных поисков растёт с {stable_hop} до {value('churn', 'can', 'hops')}. "
        "Обходы вокруг недоступных узлов и устаревшие локальные записи удлиняют поиск.",
        f"У ping-pong успешны {number(rate('churn', 'ping_pong'))} % запросов. У успешных "
        "попыток средняя задержка ниже, чем в стабильной сети. Эта выборка меняется с "
        "отказами. Копии могут быть найдены по короткому пути, а медленные попытки могут "
        "исчезнуть из выборки при обрыве обратной доставки или дедлайне.",
        f"CAN подтвердил критерий за {number(churn_events.recovery_s.min(), 0)}–"
        f"{number(churn_events.recovery_s.max(), 0)} с. Этот диапазон описывает "
        "успешность поисковых окон. Служебный трафик снижается, когда часть heartbeat "
        "остаётся без ACK.")

    chapter(doc, "8. Эксперимент 3. Массовое отключение")
    figure(doc, plots / "time_mass.png",
           "Рисунок 3. Вертикальная линия показывает отключение 73 узлов в момент 900 с.")
    event_time = config["mass_at_s"]
    mass_can = label_rows(recovery, "mass", "can")
    mass_ping = label_rows(recovery, "mass", "ping_pong")
    window_can = ((mass_can.first_window_pct * mass_can.first_window_n).sum()
                  / mass_can.first_window_n.sum())
    after = label_rows(times, "mass", "can")
    at_shock = after.loc[after.start_ms == event_time * 1000, "active_at_start"].mean()
    paragraphs(doc,
        f"В момент отказа число активных узлов падает до {number(at_shock, 0)}. "
        f"В первом 30-секундном окне доля успеха CAN составляет {number(window_can)} % по "
        f"трём прогонам. За весь сценарий CAN завершает {number(rate('mass', 'can'))} % поисков. "
        "До отказа и после него используются одни и те же физические связи между "
        "доступными узлами. Обходы и локальные резервные копии позволяют продолжать "
        "поиск во время отсутствия исходных владельцев.",
        f"Критерий подтверждён для CAN за {number(mass_can.recovery_s.min(), 0)}–"
        f"{number(mass_can.recovery_s.max(), 0)} с. У ping-pong диапазон "
        f"{number(mass_ping.recovery_s.min(), 0)}–{number(mass_ping.recovery_s.max(), 0)} с, "
        f"при общей доле успеха {number(rate('mass', 'ping_pong'))} %. В каждом случае "
        "порог считается относительно собственной исходной доли успешных запросов. "
        "Подтверждение произошло до начала возвращения узлов в 1 200 с.")

    chapter(doc, "9. Сопоставление алгоритмов")
    figure(doc, plots / "comparison_bars.png",
           "Рисунок 4. Средние значения по сценариям и алгоритмам.")
    paragraphs(doc,
        "Хопы, задержка и сообщения рассчитаны по всем успешным попыткам соответствующей "
        "группы. Успешность и служебный трафик на рисунке усреднены по равным по длительности "
        "временным окнам. В таблице 2 приведены доля по всем запросам и трафик, "
        "взвешенный по времени активности узлов.",
        "Таблицы маршрутизации обоих алгоритмов содержат по четыре записи. У CAN "
        "записи больше, так как содержат геометрию зоны. За heartbeat и подтверждения "
        "отвечает единая служба, поэтому расходы на обслуживание совпадают.")
    all_attempts = [
        (CASE[case], *(number(calc(case, alg, metric, "all_attempts")["mean"], 1)
                       for metric in ("messages", "latency_ms") for alg in ALGORITHMS))
        for case in SCENARIOS
    ]
    grid(doc, ("Сеть", "Сообщения CAN", "Сообщения ping-pong",
               "Задержка CAN, мс", "Задержка ping-pong, мс"),
         all_attempts, (3.45, 3.15, 3.6, 3.2, 3.6), numeric_from=1)
    stable_cost = float(calc("stable", "ping_pong", "messages", "all_attempts")["mean"])
    paragraphs(doc, "Таблица 5. Средние значения по всем попыткам поиска.",
        f"В стабильной сети ping-pong отправляет в среднем {number(stable_cost, 1)} "
        "сообщения на попытку. В этот показатель входит трафик запросов, которые "
        "исчерпали дедлайн. Среди одних успешных запросов средняя стоимость ниже.")

    chapter(doc, "10. Распределения метрик")
    figure(doc, plots / "comparison_boxplot.png",
           "Рисунок 5. Медианы, межквартильные размахи и усы распределений.")
    paragraphs(doc,
        "Диапазон задержек у ping-pong значительно шире. Успешный запрос может найти "
        "ключ локально или дойти до владельца вблизи дедлайна. На графике "
        "отдельные точки за пределами усов скрыты. Минимумы, максимумы и P95 приведены "
        "в таблицах и в исходной сводке.",
        "Восстановление имеет ступенчатые значения, поскольку проверка выполняется по "
        "30-секундным окнам. Значение 60 с также возможно, если наблюдавшаяся доля "
        "успеха сразу сохраняется выше порога.")

    chapter(doc, "11. Обсуждение и выводы")
    doc.add_heading("Ограничения модели", level=2)
    paragraphs(doc,
        "Исходный CAN динамически делит зоны при входе узла, объединяет подходящие "
        "зоны при выходе и согласует захват зоны между соседями [1, §§ 2.2–2.3]. "
        "В лабораторной сетка фиксирована, а ответственность за чтение временно "
        "берут соседи с копией. Реплики заранее размещены, обновлений данных в опыте нет. "
        "В модели отсутствуют очереди, перегрузка каналов, фоновая потеря пакетов и "
        "стоимость начального размещения копий.",
        "Служебный трафик отражает выбранную общую реализацию heartbeat. "
        "Доля успеха ping-pong зависит от дедлайна, задержки ребра, порядка обхода и "
        "размера сети. При групповой ротации 18 узлов сохраняется общая доля отказов, "
        "поэтому этот тест описывает скорость адаптации при изменении состава сети.",
        "Время восстановления измеряет достижение относительного порога на запросах. "
        "В частности, похожие времена CAN и ping-pong в массовом опыте соответствуют "
        "разным абсолютным уровням успешности.")
    doc.add_heading("Выводы", level=2)
    paragraphs(doc,
        f"CAN достиг {number(rate('stable', 'can'), 0)} % успеха в стабильной сети, "
        f"{number(rate('churn', 'can'))} % при churn и {number(rate('mass', 'can'))} % "
        "при массовом отключении. В каждой конфигурации успешные CAN-запросы проходили "
        "меньше хопов и создавали меньше сообщений. Для этого в таблицах хранятся координаты зон.",
        f"Ping-pong требует только ID соседей. При дедлайне 2,5 с его доля успеха "
        f"составила {number(min(rate(case, 'ping_pong') for case in SCENARIOS))}–"
        f"{number(max(rate(case, 'ping_pong') for case in SCENARIOS))} %. "
        "В данной топологии локальная геометрия CAN позволяет обслужить больше "
        "запросов в том же бюджете времени.")
    doc.add_heading("Источники", level=2)
    for entry, title, url in (
        ("1. Ratnasamy S., Francis P., Handley M., Karp R., Shenker S. ",
         "A Scalable Content-Addressable Network", "https://doi.org/10.1145/383059.383072"),
        ("2. Python Software Foundation. ", "hashlib", "https://docs.python.org/3/library/hashlib.html"),
        ("3. NetworkX Developers. ", "grid_2d_graph",
         "https://networkx.org/documentation/stable/reference/generated/networkx.generators.lattice.grid_2d_graph.html"),
    ):
        item = doc.add_paragraph(entry)
        hyperlink(item, title, url)
        if entry.startswith("1."):
            item.add_run(". ACM SIGCOMM, 2001. DOI 10.1145/383059.383072.")
    doc.add_paragraph("4. Методические указания к ЛР № 2 «Распределённый поиск, DHT». Текст задания.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    doc.save(destination)
