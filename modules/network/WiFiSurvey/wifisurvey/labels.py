"""Conservative radio-link descriptions; no internet/throughput attribution."""
from .core import Snapshot,safe_label

STATUS={'ok':('Status observed','Статус получен'),'partial':('Partial evidence','Неполные данные'),'no_managed_adapters':('No managed Wi-Fi adapter reported','Не обнаружен клиентский Wi-Fi-адаптер'),'permission_denied':('Status permission denied','Доступ к статусу запрещён'),'backend_unavailable':('Status backend unavailable','Источник статуса недоступен')}
STATE={'connected':('Connected','Подключён'),'disconnected':('Disconnected','Не подключён'),'connecting':('Connecting','Подключается'),'disconnecting':('Disconnecting','Отключается'),'unknown':('Unknown','Неизвестно'),'unavailable':('Unavailable','Недоступен'),'unmanaged':('Unmanaged','Не управляется')}
WARN={'netsh_unavailable_or_timeout':('netsh unavailable or timed out','netsh недоступен или тайм-аут'),'status_permission_denied':('OS denied Wi-Fi status access','ОС запретила доступ к статусу Wi-Fi'),'netsh_failed':('netsh status query failed','Ошибка запроса netsh'),'netsh_output_unrecognized':('netsh output language/format unrecognized','Не распознан язык/формат netsh'),'adapter_limit_reached':('Adapter observation limit reached','Достигнут лимит адаптеров'),'some_metrics_or_state_unknown':('Some link metrics or state unavailable','Часть показателей или статусов недоступна'),'iw_link_unavailable':('iw link unavailable/timeout','iw link недоступен/тайм-аут'),'iw_link_failed':('iw link query failed','Ошибка запроса iw link'),'metrics_unavailable_status_only':('nmcli status only; radio metrics not available','Только статус nmcli; радиопоказатели недоступны'),'nmcli_output_unrecognized':('nmcli output unrecognized','Не распознан вывод nmcli'),'iw_output_unrecognized':('iw output unrecognized','Не распознан вывод iw'),'iw_nmcli_unavailable_or_failed':('iw/nmcli unavailable or failed','iw/nmcli недоступны или ошибка'),'unsupported_platform':('Unsupported platform','Платформа не поддерживается')}
CHANGES={'adapter_observed':('Adapter observed','Адаптер наблюдался'),'adapter_not_observed':('Adapter not observed in new sample','Адаптер не наблюдался в новом замере'),'state_changed':('Connection state changed','Изменился статус подключения'),'ssid_changed':('Observed SSID changed','Изменился наблюдаемый SSID'),'bssid_changed':('Observed BSSID changed','Изменился наблюдаемый BSSID'),'channel_changed':('Channel changed','Изменился канал'),'frequency_mhz_changed':('Frequency changed','Изменилась частота'),'band_changed':('Band changed','Изменился диапазон'),'rssi_dbm_changed':('RSSI changed','Изменился RSSI'),'signal_percent_changed':('Reported signal percentage changed','Изменился процент сигнала'),'tx_mbps_changed':('Transmit link rate changed','Изменилась скорость линии TX'),'rx_mbps_changed':('Receive link rate changed','Изменилась скорость линии RX')}


def metric(value,unit=''):
    if value is None:return '—'
    formatted=f'{value:g}' if isinstance(value,(int,float)) else str(value)
    return formatted+unit


def finding(a,language):
    ru=language=='ru';notes=[]
    if a.state=='disconnected':notes.append('Не подключён к точке доступа. Это не проверка интернета.' if ru else 'Not connected to an access point. Internet was not tested.')
    elif a.state=='connected':
        if a.rssi_dbm is not None and a.rssi_dbm<=-75:notes.append('Наблюдаемый RSSI ≤ −75 dBm; слабый сигнал возможен, причина не доказана.' if ru else 'Reported RSSI ≤ −75 dBm; weak signal is possible, cause not established.')
        if a.signal_percent is not None and a.signal_percent<=35:notes.append('Низкий процент сигнала по данным адаптера; шкала зависит от драйвера.' if ru else 'Low adapter-reported signal percentage; scale depends on the driver.')
        if a.rssi_dbm is None and a.signal_percent is None:notes.append('Радиопоказатели недоступны; получен только статус.' if ru else 'Radio metrics unavailable; status only.')
        if not notes:notes.append('Подключение наблюдается; исправность интернета не проверялась.' if ru else 'Connection observed; internet health was not checked.')
    else:notes.append('По текущему статусу нельзя установить качество связи.' if ru else 'Current status does not establish link quality.')
    return ' '.join(notes)


def snapshot_text(snapshot:Snapshot,language:str,private:bool=False)->str:
    ru=int(language=='ru');lines=[f'WiFiSurvey · {snapshot.captured_utc} · {snapshot.backend}',STATUS[snapshot.status][ru]]
    for i,a in enumerate(snapshot.adapters):
        name=safe_label(a.name) if private else f'adapter-{i+1}'
        lines.append(f'{name} | {STATE[a.state][ru]} | RSSI {metric(a.rssi_dbm," dBm")} | Signal {metric(a.signal_percent,"%")} | CH {metric(a.channel)} | {metric(a.band)} | TX/RX {metric(a.tx_mbps)}/{metric(a.rx_mbps)} Mb/s')
        if private:lines.append(f'  SSID: {safe_label(a.ssid) if a.ssid else "—"} | BSSID: {a.bssid or "—"}')
        lines.append('  '+finding(a,language))
    lines.extend(WARN.get(w,(w,w))[ru] for w in snapshot.warnings)
    lines.append('Скорости TX/RX — скорость радиолинии, не измеренная скорость интернета; процент сигнала не преобразуется в dBm.' if ru else 'TX/RX are reported link rates, not measured internet throughput; signal percent is not converted into dBm.')
    return '\n'.join(lines)
