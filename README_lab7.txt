Лабораторная работа №7 — ATELIER

В PyCharm запустить существующий Flask-проект pchmi.
Требуются Node.js, Playwright (npm install playwright) и Microsoft Edge.
Если адрес отличается от порта 5077, в PowerShell задать
$env:ATELIER_URL = 'http://127.0.0.1:5000/catalog'
Запустить: node measure_lab7.cjs
Для пересборки PDF: установить reportlab и запустить python report_lab7.py.
raw.json содержит исходные замеры; trace.json открывается в Performance
через Load profile. catalog.png и mobile.png показывают проверенные страницы.
