# Network Guardian

Windows-приложение для диагностики интернет-соединения. Проект развивается поэтапно: диагностическое ядро, графический интерфейс, анализ и последующие возможности.

## Текущее состояние

- Диагностическое ядро и CLI реализованы.
- Графический интерфейс PySide6 реализован; владелец ранее подтвердил, что окно запускается.
- QUEST 003 (сетевые интерфейсы и первичное обнаружение VPN) и QUEST 004 (состояние VPN и анализ IPv4-маршрутов) реализованы в ветке разработки.
- Владелец предоставил два живых отчёта Windows 10 от 2026-12-25: с включённым Happ/Xray TUN и с выключенным. При включённом TUN VPN распознан как `likely_active`, а Find-NetRoute для 1.1.1.1 выбирает интерфейс Happ; при выключенном VPN оба метода выбора маршрута указывают на Ethernet.
- В исходном отчёте владельца от 2026-12-25 при включённом TUN общий выбор /0 оставался `unknown` из-за отсутствующей InterfaceMetric. После этого добавлен резервный сбор метрики через `netsh`; его фактический результат на компьютере владельца ещё нужно проверить.
- Сборщик теперь сверяет список адаптеров и IPv4-маршруты повторно в конце диагностики. Если состояние изменилось, VPN- и маршрутные выводы помечаются как недостоверные; GUI показывает состояние согласованности снимка.
- GitHub Actions на Windows Server 2025 / Python 3.14.11 для QUEST 005 code/test commit `bc5fb1e` (run `51848912707`) успешно выполнил компиляцию, live smoke-test PowerShell-сборщика (`status: ok`) и **65/65 unit-тестов**. Владелец ранее подтвердил 59/59 тестов на Windows 10 и затем проверил destination-specific функцию в GUI с VPN выключенным и включённым: в обоих случаях таблица совпала с Find-NetRoute (`match`), снимки были `stable`, интерфейс и VPN-корреляция соответствовали режиму.

Актуальное техническое задание: [2.0 Network Guardian — единое техническое задание и регламент разработки](2.0%20Network%20Guardian%20%E2%80%94%20%D0%B5%D0%B4%D0%B8%D0%BD%D0%BE%D0%B5%20%D1%82%D0%B5%D1%85%D0%BD%D0%B8%D1%87%D0%B5%D1%81%D0%BA%D0%BE%D0%B5%20%D0%B7%D0%B0%D0%B4%D0%B0%D0%BD%D0%B8%D0%B5%20%D0%B8%20%D1%80%D0%B5%D0%B3%D0%BB%D0%B0%D0%BC%D0%B5%D0%BD%D1%82%D0%B0%20%D1%80%D0%B0%D0%B7%D1%80%D0%B0%D0%B1%D0%BE%D1%82%D0%BA%D0%B8.md).

## Требования

- Windows 10 или новее
- Python 3.12+
- Для графического интерфейса — PySide6

## Установка зависимостей GUI

```powershell
python -m pip install -r requirements.txt
```

## Запуск

CLI-режим остаётся доступен:

```powershell
python main.py
python main.py cloudflare.com
python main.py --json
```

Графический интерфейс:

```powershell
python gui.py
```

## Тесты

```powershell
python -m compileall -q src tests
python -m unittest discover -s tests -v
```

Тесты запускаются из корня репозитория. CI дополнительно выполняет их на Windows с Python 3.14.

## Что проверяется

- Локальный IPv4 и IPv4-шлюз по умолчанию.
- Ответ шлюза на ICMP ping.
- Внешнее TCP-соединение с 1.1.1.1:443 и серия TCP-подключений.
- DNS-разрешение домена системным резолвером.
- Настроенные DNS-серверы по сетевым интерфейсам Windows.
- Независимый DNS A-запрос к Cloudflare 1.1.1.1 по UDP/53 и сравнение ответов.
- HTTPS/TLS handshake, HTTP-ответ и короткий маршрут через Windows `tracert`.
- Сетевые адаптеры, IP/DNS/gateway, IPv4-маршруты и сигналы состояния VPN. Radmin VPN показывается как отдельная виртуальная overlay-сеть, но не включает статус интернет-VPN.

## Графический интерфейс

- Краткий обзор интернета, DNS, сайта и шлюза.
- Вкладка «Сеть и VPN» с адаптерами, адресами, DNS, шлюзами и результатами анализа маршрутов.
- Экспертная вкладка с полным JSON-отчётом.
- Диагностика выполняется в отдельном потоке, окно остаётся отзывчивым.
- CLI и JSON-режим сохраняются независимо от GUI.

## VPN: что именно означает результат

Состояние VPN и выбор маршрута — разные результаты:

- `confirmed` — Windows сообщает об активном VPN-профиле.
- `likely_active` — найден активный адаптер с распознаваемыми признаками VPN-туннеля. Одного факта, что адаптер виртуальный, недостаточно: нужен распознаваемый маркер туннельного драйвера. Radmin VPN/Famatech overlay-адаптер, Teredo и стандартные WAN Miniport сами по себе не считаются интернет-VPN-туннелем.
- `not_detected` — доступные признаки не найдены; это не доказывает отсутствие неизвестного VPN или прокси. Если маршрут при этом определён, `traffic_through_vpn: no` означает только, что он не использует обнаруженный VPN-интерфейс.
- `unknown` — данных недостаточно или сбор сведений завершился ошибкой.

Для сопоставления Windows VPN-профиля с адаптером используется только подтверждённый индекс существующего адаптера или точное совпадение имени профиля с именем/alias адаптера. Если сопоставить профиль не удалось, сам профиль может оставаться `confirmed`, но использование именно этого профиля маршрутом остаётся `unknown`.

## Анализ IPv4-маршрутов

Приложение показывает три независимых результата:

1. Таблица маршрутов `0.0.0.0/0`. Для сравнения маршрутов через разные интерфейсы используются обе метрики: `RouteMetric` и `InterfaceMetric`. Метрика интерфейса берётся из `Get-NetIPInterface`; если она отсутствует, приложение дополнительно проверяет числовую колонку `Met` команды `netsh interface ipv4 show interfaces`. Источник метрики показывается в отчёте. Если источники дают конфликтующие значения, метрика остаётся неизвестной. Если все кандидаты /0 относятся к одному интерфейсу, можно определить интерфейс без сравнения метрик, но это не обязательно определяет конкретный next hop. Если кандидаты относятся к разным интерфейсам и метрики неполные или дают ничью, выбор — `unknown`.
2. Пара split-tunnel маршрутов `0.0.0.0/1` и `128.0.0.0/1`. Она специфичнее /0 и анализируется отдельно. Если интерфейс нельзя определить однозначно, приложение не делает общий вывод.
3. `Find-NetRoute` для контрольного адреса `1.1.1.1`. Windows возвращает смешанный вывод; приложение оставляет объект `MSFT_NetRoute` и не принимает сопутствующий объект IP-адреса за маршрут.

Важно: `EffectiveMetric`, который иногда отображается в форматированном выводе PowerShell, не считается гарантированным свойством объекта CIM `MSFT_NetRoute`. Приложение не полагается на это поле и не восстанавливает его из неполных данных. Дополнительная проверка через `netsh` используется только как резервный источник метрики интерфейса, если PowerShell не вернул значение; конфликтующие наблюдения не разрешаются догадкой.

**Наблюдение владельца от 2026-12-25:** при включённом Happ/Xray TUN `Find-NetRoute` для 1.1.1.1 выбрал интерфейс Happ, тогда как выбор по общей таблице /0 остался `unknown` из-за отсутствующей InterfaceMetric. При выключенном TUN оба метода выбрали Ethernet. Это подтверждает разницу между destination-specific выбором Windows и общей оценкой /0; результат Find-NetRoute не доказывает успешный внешний VPN egress.

Эти результаты показывают выбор Windows по таблице и для одного контрольного адреса. Они не доказывают успешный внешний выход через VPN, не проверяют каждый адрес назначения и не анализируют IPv6.

## Анализ маршрута к проверяемому сайту

При запуске диагностики приложение отдельно запрашивает A- и AAAA-записи через Windows DNS Client (`Resolve-DnsName`). Это обходит выявленное на одной из проверенных систем ограничение Winsock/Python `getaddrinfo`, который не возвращал IPv6-адреса, хотя PowerShell их видел. IPv4-адреса используются для анализа маршрута Windows, IPv6-адреса показываются отдельно. Если у домена есть только IPv6-адреса, DNS-результат получает статус `no_ipv4_records`, а не `nxdomain`.

- Таблица IPv4 анализируется по правилу longest-prefix match: более длинный префикс имеет приоритет над /0.
- Если для одинаково специфичных маршрутов есть несколько интерфейсов, сравниваются RouteMetric + InterfaceMetric. При неполных метриках или равенстве между интерфейсами выбор остаётся `unknown`.
- Windows `Find-NetRoute` вызывается для того же адреса назначения. Отчёт отдельно показывает совпадение, расхождение или невозможность сверки.
- Если DNS не вернул IPv4-адрес, анализ IPv4-маршрута к сайту пропускается; приложение не подменяет адрес назначения контрольным IP. В GUI явно указано, что `Find-NetRoute` не выполнялся из-за отсутствия IPv4-адреса.
- Результат показывает выбор маршрута в Windows, но не подтверждает успешную передачу данных или внешний IP VPN.

На текущем этапе анализируется первый IPv4-адрес из DNS-ответа. Для IPv6 добавлены отдельные TCP/TLS и HTTPS/HTTP-проверки по AAAA-адресам, полный сбор IPv6-таблицы маршрутов, Windows Find-NetRoute для того же адреса и IPv6-вариант tracert. IPv6-подключение выполняется к проверенному числовому адресу, при этом TLS SNI и проверка сертификата используют исходное имя узла.

## Ограничения

- Отсутствие ответа на ping не доказывает неисправность шлюза.
- Серия TCP-подключений измеряет время установки TCP-соединения, а не ICMP-задержку и не потерю IP-пакетов.
- Traceroute может не получить ответ от отдельных маршрутизаторов из-за фильтрации.
- HTTP-коды 403/404 означают, что сервер ответил; сами по себе они не доказывают сетевую недоступность.
- Сторонние VPN-клиенты и прокси-режимы могут не публиковать распознаваемые системные признаки.
- IPv6-маршруты анализируются по longest-prefix match; метрики сравниваются только при наличии однозначных RouteMetric и InterfaceMetric. Пара ::/1 + 8000::/1 показывается отдельно, а выбранный интерфейс сверяется с Find-NetRoute и сопоставляется с обнаруженными VPN-интерфейсами. Это не доказывает внешний VPN egress.
- Программа не делает выводов о блокировке ресурса по одному неудачному тесту.
- Сетевые настройки не изменяются.


## QUEST 007 — диагностика конфигурации IPv6

Дополнительно к проверке транспорта и таблицы маршрутов приложение собирает:

- состояние привязки IPv6 (ms_tcpip6) для сетевых адаптеров;
- состояние IPv6-интерфейсов и назначенные IPv6-адреса;
- состояние адресов: link-local fe80:: не считается достаточным для доступа в Интернет, ULA fc00::/7 отделяется от глобальных/прочих unicast;
- наличие IPv6 default route и маршрута к конкретному AAAA-адресу;
- ответ IPv6-шлюза на один ICMPv6 ping, если у default route есть next hop.

Диагнозы включают ipv6_disabled, no_usable_address, no_default_route, gateway_no_reply, gateway_reply, route_present и unknown. Отсутствие ответа на ping имеет низкую уверенность и не доказывает неисправность шлюза. Если IPv6-снимок изменился или его согласованность не подтверждена, причина остаётся unknown.

QUEST007 реализован в ветке разработки. Windows CI run 51859249947 прошёл: компиляция, live smoke-test существующего Windows-сборщика интерфейсов и 92/92 unit-теста. Проверка новых IPv6-полей на Windows 10 владельца ещё требуется.

После анализа двух отчётов владельца расширен вывод диагностики IPv6: теперь он показывает назначенные адреса и их AddressState, тип/префикс, принадлежность активному интерфейсу, статистику состояний и активные интерфейсы без подтверждённого результата `ms_tcpip6`. Windows CI run 51859777632 прошёл: компиляция, live collector smoke-test и 94/94 unit-теста. Проверка новых полей на Windows 10 владельца ожидается.

## QUEST 006 — IPv6 (implementation and owner route verification completed)

- IPv6 HTTPS/TLS and HTTP checks use AAAA addresses returned by Windows DNS Client; TLS hostname verification and SNI remain bound to the original hostname.
- IPv6 route analysis collects the IPv6 route table and interface metrics, applies longest-prefix match, checks default and split-tunnel routes, and compares the selected interface with Find-NetRoute for the first resolved AAAA address. This is route-selection evidence, not proof of VPN egress.
- Traceroute selects Windows tracert -6 for IPv6-only targets and -4 otherwise.
- IPv6 snapshot consistency is checked independently by comparing initial/final adapter and IPv6-route fingerprints; unstable snapshots suppress route/VPN conclusions.
- Windows error 10051 remains classifiable as `no_route` even when the socket layer wraps the original Winsock exception.
- If system DNS returns no IPv4 A-records, IPv4 HTTP/HTTPS checks are marked `not_available` and skipped instead of reporting a misleading `getaddrinfo` error.
- The owner verified on Windows 10 that both `ipv6.google.com` (IPv6-only) and `google.com` (dual-stack) resolve correctly; both reports show a stable IPv6 route snapshot with no matching IPv6 route, while IPv4 HTTPS/HTTP work for the dual-stack target. Regression-fix CI is pending.


### IPv6 AddressState representation

Windows may expose Get-NetIPAddress.AddressState as the numeric NL_DAD_STATE enum in PowerShell JSON. Network Guardian normalizes both numeric and textual forms (0=Invalid, 1=Tentative, 2=Duplicate, 3=Deprecated, 4=Preferred), retains the raw value in address_state_raw, and displays both values in the GUI. This prevents a numeric 4 from being misclassified as a non-Preferred address. Correct address-state classification does not itself imply that a global IPv6 address or usable IPv6 route exists.
