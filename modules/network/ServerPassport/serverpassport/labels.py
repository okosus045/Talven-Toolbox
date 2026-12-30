"""Conservative summaries, redacted by default."""
from .core import Snapshot,Comparison

CODES={
 'endpoint_added':('New endpoint added','Добавлена новая точка'),
 'endpoint_removed':('Endpoint no longer included','Точка больше не указана'),
 'protocol_changed_not_comparable':('Protocol changed; not comparable','Протокол изменён; сравнение невозможно'),
 'endpoint_target_changed':('Target hostname or port changed','Изменён адрес или порт цели'),
 'dns_state_changed':('DNS result changed','Изменилось состояние DNS'),
 'resolved_addresses_changed':('Observed public address set changed','Изменился набор публичных IP'),
 'dns_address_visibility_changed':('Public address visibility changed','Изменилась доступность публичных адресов'),
 'probe_state_changed':('Probe result changed','Изменился результат проверки'),
 'sampled_address_changed':('Sampled IP changed; backend may differ','Изменился проверяемый IP; сервер может отличаться'),
 'verified_certificate_changed':('Recorded TLS certificate fingerprint changed','Изменился записанный отпечаток TLS-сертификата'),
 'certificate_visibility_changed':('Recorded certificate visibility changed','Изменилась доступность записанного сертификата'),
 'certificate_expiry_changed':('Certificate expiry changed','Изменился срок действия сертификата'),
 'http_status_changed':('Observed HTTP status changed','Изменился HTTP-статус'),
 'ssh_observed_keys_changed_verify_out_of_band':('SSH host-key fingerprints changed: stop and verify using trusted provider/console evidence before login','Отпечатки SSH изменились: не входите до сверки через доверенную консоль или провайдера'),
 'ssh_key_visibility_changed':('SSH host-key visibility changed; identity not established','Изменилась доступность ключей SSH; личность сервера не установлена'),
 'same_observations':('Comparable observations unchanged','Сопоставимые наблюдения не изменились'),
 'no_new_evidence':('No conclusive new evidence','Новых достоверных данных нет'),
 'ssh_observation_not_identity_verification':('SSH key observation alone does not authenticate a machine','Наблюдение SSH-ключа не подтверждает личность сервера'),
}
DNS={'literal_ip':('Public IP literal','Явный публичный IP'),'resolved':('Resolved','Разрешено'),'resolved_partial_non_public':('Resolved; non-public addresses excluded','Разрешено; непубличные IP исключены'),'dns_unknown':('Unknown / timed out','Неизвестно / тайм-аут'),'dns_failed':('Failed','Ошибка'),'non_public_blocked':('Non-public target blocked','Непубличная цель заблокирована')}
PROBE={'dns_only':('DNS only','Только DNS'),'not_run':('Not run','Не проверялось'),'no_public_address':('No public address to probe','Нет публичного IP для проверки'),'https_response':('Reported verified HTTPS response','Записанный ответ HTTPS с проверкой TLS'),'http_unknown':('Reported TLS verification, HTTP response unknown','Записанная проверка TLS, HTTP-ответ неизвестен'),'tls_certificate_rejected':('TLS certificate rejected','Сертификат TLS отклонён'),'tls_error':('TLS failed','Ошибка TLS'),'timeout':('Timed out','Тайм-аут'),'connection_refused':('Connection refused','Соединение отклонено'),'connection_or_http_error':('Connection / HTTP error','Ошибка соединения / HTTP'),'keyscan_unavailable_or_timeout':('Keyscan unavailable / timeout','Keyscan недоступен / тайм-аут'),'ssh_keys_observed_unverified':('SSH keys observed, not authenticated','SSH-ключи наблюдались, не подтверждены'),'ssh_keys_not_observed':('No SSH keys observed','SSH-ключи не наблюдались')}


def snapshot_text(snapshot:Snapshot,language:str,private:bool=False)->str:
    ru=int(language=='ru');lines=['ServerPassport · '+snapshot.captured_utc]
    for i,o in enumerate(snapshot.observations):
        name=o.endpoint.alias if private else f'endpoint-{i+1}'
        lines.append(f'{name} [{o.endpoint.kind}] · DNS: {DNS[o.dns_state][ru]} ({len(o.addresses)}) · {PROBE[o.probe_state][ru]}'+(f' · HTTP {o.http_status}' if o.http_status is not None else ''))
        if o.cert_expiry:lines.append(('Срок TLS: ' if ru else 'TLS expires: ')+o.cert_expiry)
        if private:
            lines.append(f'  {o.endpoint.host}:{o.endpoint.port} · '+', '.join(o.addresses))
            if o.cert_sha256:lines.append('  TLS SHA256: '+o.cert_sha256)
            lines.extend('  '+key for key in o.ssh_keys)
        elif o.ssh_keys:lines.append(('Наблюдалось SSH-ключей: ' if ru else 'SSH keys observed: ')+str(len(o.ssh_keys)))
    lines.append('Не подтверждает личность машины; сравните SSH с доверенным источником.' if ru else 'Does not authenticate the machine; verify SSH keys through a trusted source.')
    return '\n'.join(lines)


def comparison_text(comparison:Comparison,language:str,private:bool=False)->str:
    ru=int(language=='ru');lines=['ServerPassport · '+comparison.before_utc+' → '+comparison.after_utc,'']
    for i,c in enumerate(comparison.changes):
        name=c.endpoint if private else f'endpoint-{i+1}'
        lines.append(f'{name} [{c.kind}]');lines.extend('  • '+CODES[code][ru] for code in c.codes)
    lines.append('Это записанные наблюдения, не повторно проверенные и не доказательство причины сбоя.' if ru else 'These are recorded observations, not independently reverified or proof of outage cause.')
    return '\n'.join(lines)
