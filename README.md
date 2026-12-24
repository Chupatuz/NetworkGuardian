# Network Guardian

Windows-приложение для диагностики интернет-соединения. Проект развивается поэтапно: диагностическое ядро, графический интерфейс, анализ и последующие возможности.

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
python -m unittest discover -s tests -v
```

## Что проверяется

- Локальный IPv4 и IPv4-шлюз по умолчанию.
- Ответ шлюза на ICMP ping.
- Внешнее TCP-соединение с 1.1.1.1:443.
- Серия из пяти попыток TCP-подключения для базовой оценки стабильности.
- DNS-разрешение домена системным резолвером.
- Настроенные IPv4 DNS-серверы по сетевым интерфейсам Windows.
- Независимый DNS A-запрос к Cloudflare 1.1.1.1 по UDP/53 и сравнение ответов.
- HTTPS/TLS handshake.
- HTTP-ответ сайта и его статус-код.
- Короткий маршрут до целевого домена через Windows `tracert`.

## Графический интерфейс

- Краткий обзор интернета, DNS, сайта и шлюза.
- Экспертная вкладка с полным JSON-отчётом.
- Диагностика выполняется в отдельном потоке, окно остаётся отзывчивым.
- Вкладка «Сеть и VPN» показывает сетевые адаптеры, их тип, состояние, IP-адреса, DNS, шлюзы и наличие маршрута по умолчанию.
- VPN определяется по активным VPN-профилям Windows и распознаваемым описаниям драйверов туннелей; одно название интерфейса не считается доказательством. Состояние стороннего клиента может быть указано как «вероятно активно», а не как подтверждённое.
- IP-адреса и DNS собираются отдельными командами Windows и сопоставляются по индексу интерфейса. Названия интерфейсов сохраняются в UTF-8.
- Для выбора IPv4-маршрута используется системная `EffectiveMetric` из `Get-NetRoute`; если она недоступна, приложение рассчитывает сумму метрики маршрута и метрики интерфейса, когда обе известны.
- Если у нескольких маршрутов нет сравнимых эффективных метрик, приложение не выбирает маршрут наугад.
- Состояние VPN и маршрутизация анализируются независимо. Для IPv4 отдельно показываются анализ маршрута /0, пара split-tunnel маршрутов /1 и результат Windows Find-NetRoute для контрольного адреса. Это сведения о выборе маршрута Windows, а не подтверждение успешного VPN egress.
- CLI и JSON-режим не заменяются графическим интерфейсом.

## Ограничения

- Отсутствие ответа на ping не доказывает неисправность шлюза.
- Серия TCP-подключений измеряет время установки TCP-соединения, а не ICMP-задержку и не потерю IP-пакетов.
- Traceroute может не получить ответ от отдельных маршрутизаторов из-за фильтрации; это не доказывает неисправность.
- HTTP-коды 403/404 означают, что сервер ответил; сами по себе они не доказывают сетевую недоступность.
- Обнаружение VPN имеет ограничения: сторонние клиенты и прокси-режимы могут не публиковать VPN-профиль Windows или узнаваемый виртуальный адаптер. «VPN не обнаружен» не доказывает, что VPN отсутствует.
- Сопоставление маршрута пока относится к выбранному IPv4-маршруту по умолчанию, а не к каждому адресу назначения и не к IPv6.
- Программа пока не делает выводов о блокировке ресурса по одному неудачному тесту.
- Все проверки выполняются локально; сетевые настройки не изменяются.


## VPN state and IPv4 route interpretation

The Windows interface report keeps VPN state independent from route selection:
- `confirmed`: an active Windows VPN profile was returned by `Get-VpnConnection`.
- `likely_active`: an Up virtual adapter has a recognized tunnel-driver description.
- `not_detected`: neither signal was found (not proof that no proxy/VPN exists).
- `unknown`: collection failed or did not provide enough data.

IPv4 routing reports three separate views: the route-table analysis for `0.0.0.0/0`, longest-prefix handling of a complete `0.0.0.0/1` + `128.0.0.0/1` pair, and Windows `Find-NetRoute` for the diagnostic destination `1.1.1.1`. `Find-NetRoute` output is filtered to the `MSFT_NetRoute` object; its companion address object is not treated as a route. The destination-specific result does not claim that every IPv4 destination uses the same interface.

Route ambiguity and metric ties are reported as `unknown`; the application does not guess. This first version does not detect local HTTP/SOCKS proxies, DNS/WebRTC leaks, or verify the external VPN egress IP.
