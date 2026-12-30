"""Translate status labels without making application-health claims."""
from .core import Snapshot,History

STATUSES={
 'running':('Running','Работает'),'stopped':('Stopped','Остановлена'),'starting':('Starting','Запускается'),'stopping':('Stopping','Останавливается'),'resuming':('Resuming','Возобновляется'),'pausing':('Pausing','Приостанавливается'),'paused':('Paused','Приостановлена'),
 'active':('Active','Активна'),'reloading':('Reloading','Перезагружается'),'inactive':('Inactive','Неактивна'),'failed':('Failed','Сбой'),'activating':('Activating','Активируется'),'deactivating':('Deactivating','Деактивируется'),'maintenance':('Maintenance','Обслуживание'),'refreshing':('Refreshing','Обновляется'),
 'missing':('Missing','Не найдена'),'permission_denied':('Permission denied','Доступ запрещён'),'unknown':('Unknown','Неизвестно'),'unavailable':('Backend unavailable/failed','Источник недоступен/ошибка')}
DETAILS={'scm_status':('Service Control Manager status','Статус диспетчера служб'),'invalid_backend_response':('Invalid backend response','Некорректный ответ источника'),'missing_or_invalid_backend_row':('Missing/invalid status record','Нет корректной записи статуса'),'backend_unavailable_or_timeout':('Backend unavailable or timed out','Источник недоступен или тайм-аут'),'backend_query_failed':('Backend query failed','Ошибка запроса источника'),'backend_query_denied':('Status query denied','Запрос статуса запрещён'),'unit_not_found':('Unit not found','Юнит не найден')}


def state_text(state,language):return STATUSES.get(state,(state,state))[language=='ru']
def detail_text(detail,language):return DETAILS.get(detail,(detail,detail))[language=='ru']


def snapshot_text(snapshot:Snapshot,language:str,include_names:bool=True)->str:
    ru=language=='ru';lines=[f'ServicePulse · {snapshot.captured_utc} · {snapshot.backend}']
    for i,service in enumerate(snapshot.services):
        name=service.name if include_names else f'service-{i+1}'
        lines.append(f'{name} | {state_text(service.status,language)} | {detail_text(service.detail,language)}')
    lines.append('Статус службы не подтверждает исправность самого приложения.' if ru else 'Service manager status does not establish application health.')
    return '\n'.join(lines)
