# Hex#chat - P2P CLI/GUI-чат поверх py-libp2p.
## UX/UI - Kivy-приложение.

Возможности:
- поиск устройств в локальной сети через mDNS;
- отображение найденных пиров;
- создание общих чатов и личными обмен сообщениями;
- обмен файлами.

## Развёртка
- Windows
```
python.exe -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
pip install -e ./py-libp2p
```

- Linux
```
python -m venv venv
./venv/Scripts/activate.sh
pip install -e ./py-libp2p
```

- Android
Компиляция через kivy

## Взаимодействие с пользователем
### Запуск CLI режима
```
python .\main.py
```
- -p, --port PORT - Порт для прослушивания (0 = выбрать автоматически)
- -pass, --password PASSWORD - Пароль пользователя на основе которого вычисляется ключ
  -user, --username USERNAME  - Имя пользователя

#### Отправка/получение файлов
Отправка файла
```
 python .\py-libp2p\examples/bitswap/bitswap.py --mode provider --file <file>
```
- появится CID, PEER ID  и PORT - данные для подключения

Получение файла
```
python .\py-libp2p\examples\bitswap\bitswap.py --mode client --provider "address peer" --cid "<cid (sdlkmsd...)>" --output <dir>
```


### Графический режим (без компиляции)
```
python mainfront.py
```


# Demo

https://disk.yandex.ru/i/mozgTXIFILujJw
