"""English and Russian end-user explanations."""
from .core import Diagnosis,safe_label

FINDINGS = {
 'inventory_incomplete':('Some audio data could not be collected. The tool cannot conclude that devices are missing.','Часть сведений недоступна. Нельзя делать вывод об отсутствии устройств.'),
 'no_render_available':('No available output endpoint was found. Check cable, pairing, driver and Windows Sound settings.','Не найден доступный выход. Проверьте кабель, сопряжение, драйвер и системные настройки звука.'),
 'no_capture_available':('No available microphone endpoint was found. Check microphone connection and OS sound settings.','Не найден доступный микрофон. Проверьте подключение и системные настройки звука.'),
 'render_availability_unknown':('Output availability is unknown. The backend may not be able to query the devices.','Доступность выхода неизвестна: возможно, сервер звука недоступен.'),
 'capture_availability_unknown':('Microphone availability is unknown. No microphone signal was recorded.','Доступность микрофона неизвестна. Запись звука не выполнялась.'),
 'render_default_unknown':('No default output could be determined. Select the intended speakers/headphones in system Sound settings.','Не удалось определить выход по умолчанию. Выберите нужные колонки или наушники в настройках звука.'),
 'capture_default_unknown':('No default input could be determined. Select the intended microphone in system Sound settings.','Не удалось определить вход по умолчанию. Выберите нужный микрофон в настройках звука.'),
 'render_default_not_available':('A reported default output is disabled, absent or unplugged. Check its connection or select another device.','Выход по умолчанию отключён или не подключён. Проверьте устройство либо выберите другое.'),
 'capture_default_not_available':('A reported default microphone is disabled, absent or unplugged. Check its connection or select another device.','Микрофон по умолчанию отключён или не подключён. Проверьте устройство либо выберите другое.'),
 'render_default_virtual':('The default output appears virtual. If speakers are silent, check whether you intentionally route sound through a virtual cable.','Выход по умолчанию похож на виртуальное устройство. Если колонки молчат, проверьте, намеренно ли звук направлен в виртуальный кабель.'),
 'capture_default_virtual':('The default input appears virtual. The application receives whatever the cable source supplies, not necessarily a physical microphone.','Вход по умолчанию похож на виртуальное устройство. Приложение получает сигнал из кабеля, а не обязательно из физического микрофона.'),
 'render_default_monitor':('A monitor endpoint is selected as output; check the intended device.','Выбран мониторный выход; проверьте нужное устройство.'),
 'capture_default_monitor':('The default input monitors a playback stream, rather than a physical microphone. Check app input settings.','Вход по умолчанию является монитором воспроизводимого звука, а не физическим микрофоном. Проверьте настройки входа приложения.'),
 'render_communication_default_differs':('The Windows communications output differs from multimedia. Check the voice-call application output selection.','Выход связи Windows отличается от мультимедийного. Проверьте выбор выхода в приложении звонков.'),
 'capture_communication_default_differs':('The Windows communications microphone differs from multimedia. Check the voice-call application input selection.','Микрофон связи Windows отличается от мультимедийного. Проверьте выбор входа в приложении звонков.'),
 'virtual_cable_routing_hint':('For virtual cables, play/send to the virtual playback input and select its corresponding capture output in the receiving app. The pairing and cable signal are not verified.','Для виртуального кабеля направьте звук в виртуальный вход воспроизведения, а в принимающем приложении выберите соответствующий выход записи. Соответствие кабелей и наличие сигнала не проверены.'),
 'endpoint_state_unknown':('At least one device state could not be interpreted.','Не удалось определить состояние одного или нескольких устройств.'),
 'no_obvious_endpoint_issue':('No obvious endpoint problem was found. This does not prove that audible sound or microphone input works.','Явной проблемы с устройствами не найдено. Это не гарантирует, что звук слышен или микрофон работает.'),
 'app_routing_not_observed':('Application-specific routing, mute, physical volume, microphone permissions and actual sound are not measured. Check them in the application and system settings.','Маршрутизация отдельных приложений, отключение звука, физическая громкость, доступ к микрофону и фактический сигнал не проверяются. Проверьте их в приложении и настройках ОС.'),
}

STATE = { 'active':('Active','Активно'),'running':('Running','Работает'),'idle':('Idle','Ожидание'),'suspended':('Suspended (normal if idle)','Приостановлено (норма в простое)'), 'disabled':('Disabled','Отключено'),'unplugged':('Unplugged','Не подключено'),'not_present':('Not present','Отсутствует'),'unknown':('Unknown','Неизвестно')}
ROLES = {'default':('Default','По умолчанию'),'console':('Console','Системный'),'multimedia':('Multimedia','Мультимедиа'),'communications':('Communications','Связь')}
TONE = {'playback_command_completed':('Playback API completed. Did you actually hear the tone?','Воспроизведение завершилось. Вы действительно услышали тон?'),'playback_failed':('Playback API failed. Check default output and sound service.','Не удалось воспроизвести. Проверьте выход и службу звука.'),'playback_unavailable':('Playback command unavailable on this system.','Команда воспроизведения недоступна.')}


def local_report(diagnosis: Diagnosis, language: str, include_names: bool=False) -> str:
    ru=int(language=='ru'); counts={'render':0,'capture':0}
    lines=['AudioDoctor · '+diagnosis.inventory.backend, 'Полнота: ' + ('да' if diagnosis.inventory.complete else 'нет') if ru else 'Complete inventory: '+str(diagnosis.inventory.complete)]
    if diagnosis.inventory.warnings:lines.append('Warnings: '+', '.join(diagnosis.inventory.warnings))
    lines.append('')
    for endpoint in diagnosis.inventory.endpoints:
        counts[endpoint.flow]+=1
        name=safe_label(endpoint.name) if include_names else f'{endpoint.flow}-{counts[endpoint.flow]}'
        roles=', '.join(ROLES.get(role,(role,role))[ru] for role in endpoint.roles) or '—'
        lines.append(f'{name} | {STATE.get(endpoint.state,(endpoint.state,endpoint.state))[ru]} | {roles}')
    lines.append('')
    lines.extend(FINDINGS[item][ru] for item in diagnosis.findings)
    return '\n'.join(lines)
