"""User-facing structural finding descriptions, not recovery instructions."""
from .core import AuditReport,Issue

CODES={
 'world_inaccessible_or_link':('World folder unavailable or linked','Папка мира недоступна или является ссылкой'),
 'active_world_skipped':('Active/exclusive world lock detected; audit skipped or stopped','Обнаружена активная блокировка мира; проверка остановлена'),
 'world_lock_unverified':('Cannot verify world lock; audit skipped or stopped','Не удалось проверить блокировку мира; проверка остановлена'),
 'level_dat_truncated':('level.dat has an incomplete file header','Неполный заголовок level.dat'),
 'level_dat_not_gzip':('level.dat does not start with the expected GZip magic','В level.dat нет ожидаемого заголовка GZip'),
 'level_dat_changed':('level.dat changed during inspection','level.dat изменился при проверке'),
 'level_dat_missing':('level.dat not found; world metadata may be missing','level.dat не найден; возможно отсутствуют метаданные мира'),
 'level_dat_inaccessible':('level.dat inaccessible or linked','level.dat недоступен или является ссылкой'),
 'directory_inaccessible':('Directory inaccessible or linked; skipped','Папка недоступна или является ссылкой; пропущена'),
 'unexpected_region_filename':('Unexpected .mca filename; skipped','Необычное имя .mca; пропущено'),
 'overworld_region_missing':('Overworld region directory missing','Отсутствует папка region основного мира'),
 'directory_limit_reached':('Dimension traversal bound reached','Достигнут предел обхода измерений'),
 'directory_entry_limit_reached':('Directory entry bound reached','Достигнут предел числа элементов'),
 'region_limit_reached':('Configured region inspection limit reached','Достигнут предел числа проверяемых регионов'),
 'no_region_directories':('No recognized region directories found','Не найдены папки регионов'),
 'region_inaccessible_or_link':('Region file inaccessible or linked; skipped','Файл региона недоступен или является ссылкой; пропущен'),
 'region_header_truncated':('Incomplete 8 KiB Anvil region header','Неполный заголовок региона Anvil (8 КиБ)'),
 'region_partial_trailing_sector':('Region size is not a multiple of 4096 bytes','Размер региона не кратен 4096 байтам'),
 'invalid_location_entry':('Sector offset/count pair is inconsistent','Некорректная пара смещения и числа секторов'),
 'overlaps_header':('Chunk allocation points into the reserved header','Сектора чанка пересекаются с заголовком'),
 'sector_out_of_bounds':('Chunk allocation extends beyond complete file sectors','Сектора чанка выходят за пределы файла'),
 'sector_overlap':('Chunk sector allocation overlaps another entry','Сектора чанка пересекаются с другим чанком'),
 'chunk_header_truncated':('Chunk length/type header is incomplete','Неполный заголовок длины/типа чанка'),
 'invalid_chunk_length':('Chunk length is zero or negative','Длина чанка нулевая или отрицательная'),
 'chunk_length_exceeds_allocation':('Chunk length exceeds allocated sectors/file bounds','Длина чанка превышает выделенные сектора или файл'),
 'unknown_compression_type':('Unrecognized compression id (possibly a newer/custom codec)','Неизвестный тип сжатия (возможно новый/особый кодек)'),
 'nonstandard_external_stub_length':('External chunk stub length differs from standard value 1','Длина указателя внешнего чанка отличается от стандартной 1'),
 'external_chunk_missing':('External chunk .mcc file missing','Отсутствует внешний чанк .mcc'),
 'external_chunk_empty':('External chunk .mcc file empty','Пустой внешний чанк .mcc'),
 'external_chunk_unverified':('External chunk inaccessible or linked','Внешний чанк недоступен или является ссылкой'),
 'region_changed_during_audit':('Region changed during inspection; structural findings discarded','Регион изменился при проверке; результаты отброшены'),
}
LOCK={'unknown':('Unknown','Неизвестно'),'active':('Active lock observed','Обнаружена активная блокировка'),'absent':('No lock file; inactivity not proven','Файл блокировки отсутствует; неактивность не доказана'),'not_observed':('No exclusive lock observed; inactivity not guaranteed','Эксклюзивная блокировка не обнаружена; неактивность не гарантирована')}
SEVERITY={'warning':('Warning','Предупреждение'),'error':('Error','Ошибка'),'info':('Info','Информация')}


def issue_text(issue:Issue,language:str)->str:
    ru=int(language=='ru');location=issue.file
    if issue.chunk_x is not None:location+=f' · chunk ({issue.chunk_x}, {issue.chunk_z})'
    values=' · '+', '.join(map(str,issue.numbers)) if issue.numbers else ''
    return f'{SEVERITY[issue.severity][ru]} | {location} | {CODES[issue.code][ru]}{values}'


def format_report(report:AuditReport,language:str)->str:
    ru=int(language=='ru')
    lines=['WorldAudit · '+(('Проверка завершена' if report.complete else 'Проверка неполная') if ru else ('Inspection complete' if report.complete else 'Inspection incomplete'))]
    lines.append(('Блокировка: ' if ru else 'Lock: ')+LOCK[report.lock_state][ru])
    lines.append((f'Регионов найдено: {report.regions_seen}; проверено: {report.regions_checked}; пропущено при чтении: {report.regions_skipped}; записей чанков: {report.chunks_allocated}; прочитано: {report.bytes_read} байт.' if ru else f'Regions found: {report.regions_seen}; checked: {report.regions_checked}; skipped during reads: {report.regions_skipped}; allocated chunk entries: {report.chunks_allocated}; bytes read: {report.bytes_read}.'))
    lines.append(('Структурные ошибки: ' if ru else 'Structural errors: ')+str(report.severity_counts.get('error',0))+'; '+('предупреждения: ' if ru else 'warnings: ')+str(report.severity_counts.get('warning',0)))
    lines.extend(issue_text(i,language) for i in report.issues)
    if sum(report.issue_counts.values())>len(report.issues):lines.append('Список примеров ограничен; общие количества сохранены.' if ru else 'Issue examples are bounded; complete observed counts retained.')
    lines.append('NBT, содержимое чанков и загрузка мира не проверены. Изменения не выполнялись.' if ru else 'NBT, chunk contents and actual world loading are not tested. No modifications made.')
    return '\n'.join(lines)
