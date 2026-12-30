"""Counter arithmetic summaries, with explicit uncertainty."""
from .core import Session,Interval

STATUS={'ok':('Observed','Получено'),'missing':('Interface/counters missing','Интерфейс/счётчики отсутствуют'),'unavailable':('Backend unavailable/timeout','Источник недоступен/тайм-аут'),'permission_denied':('Permission denied','Доступ запрещён'),'read_error':('Counter read invalid/failed','Ошибка чтения счётчика'),'observed':('Observed delta','Наблюдаемая разница'),'observed_identity_unknown':('Observed, identity unknown','Наблюдение, ID неизвестен'),'invalid_time':('Invalid time interval','Неверный интервал времени'),'observation_gap':('Observation gap','Пропуск наблюдения'),'baseline_reestablished':('New baseline after gap','Новая точка отсчёта после пропуска'),'interface_changed':('Interface identity changed','Изменился идентификатор интерфейса'),'identity_visibility_changed':('Identity visibility changed','Изменилась доступность ID'),'counter_width_changed':('Counter width changed','Изменилась разрядность счётчика'),'counter_discontinuity':('Counter decrease; interval excluded','Счётчик уменьшился; интервал исключён')}
EVENTS={'possible_wrap_32':('Possible 32-bit wrap; candidate excluded','Возможно переполнение 32 бит; оценка исключена'),'possible_wrap_64':('Possible 64-bit wrap; candidate excluded','Возможно переполнение 64 бит; оценка исключена'),'counter_decrease_reset_or_wrap_unknown':('Counter decrease; reset/wrap not established','Счётчик уменьшился; сброс/переполнение не установлены')}


def status_text(value,language):return STATUS.get(value,(value,value))[language=='ru']
def event_text(value,language):return EVENTS.get(value,(value,value))[language=='ru'] if value else '—'
def mib(bytes_value):return '—' if bytes_value is None else f'{bytes_value:,} B' if bytes_value<1048576 else f'{bytes_value/1048576:.3f} MiB'
def mbps(rate):return '—' if rate is None else f'{rate:.3g} B/s' if rate<125 else f'{rate*8/1e6:.3f} Mb/s'


def interval_text(i:Interval,language:str)->str:
    lines=f'{i.seconds:.3f}s · {status_text(i.status,language)} · RX {mib(i.rx_bytes)} / TX {mib(i.tx_bytes)} · {mbps(i.rx_bps)} / {mbps(i.tx_bps)}'
    if i.rx_event:lines+=' · RX '+event_text(i.rx_event,language)+(f' ({i.rx_possible_wrap_bytes} B)' if i.rx_possible_wrap_bytes is not None else '')
    if i.tx_event:lines+=' · TX '+event_text(i.tx_event,language)+(f' ({i.tx_possible_wrap_bytes} B)' if i.tx_possible_wrap_bytes is not None else '')
    return lines


def format_report(session:Session,language:str)->str:
    ru=language=='ru';totals=session.totals();lines=[f'NetBudget · {session.backend} · '+('выбранный интерфейс' if ru else 'selected interface')]
    lines.append(('Замеров: ' if ru else 'Samples: ')+str(len(session.samples)))
    lines.append(('Наблюдаемые байты: ' if ru else 'Observed transferred bytes: ')+f'RX {totals["observed_rx_bytes"]:,} B / TX {totals["observed_tx_bytes"]:,} B')
    lines.append(('Учтено интервалов: ' if ru else 'Counted intervals: ')+str(totals['observed_intervals'])+(' · исключено: ' if ru else ' · excluded: ')+str(totals['excluded_intervals'])+(' · ID неизвестен: ' if ru else ' · identity unknown: ')+str(totals['identity_unknown_intervals']))
    lines.extend(interval_text(i,language) for i in session.intervals[-40:])
    if len(session.intervals)>40:lines.append('Показано 40 последних интервалов.' if ru else 'Showing last 40 intervals.')
    lines.append('Это суммы только наблюдаемых интервалов, не счёт провайдера. Сбросы, возможные переполнения и пропуски исключены.' if ru else 'Totals cover only observed valid intervals, not a provider bill. Resets, possible wraps and gaps are excluded.')
    return '\n'.join(lines)
