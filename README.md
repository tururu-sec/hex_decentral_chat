# 3DOM Hex.Team – P2P-чат (py-libp2p + mDNS) 

Децентрализованный чат в локальной сети: обнаружение устройств через mDNS, обмен сообщениями и групповые чаты без центрального сервера.
## STACK

### BACKEND

Библиотека `py-libp2p`: был исправлен баг в выставлении портов службой, при использовании собирали из изходника.

Определние peers через `mDNS`

### FRONTEND

`Kivy` — это бесплатный кроссплатформенный фреймворк с открытым исходным кодом на Python, предназначенный для разработки приложений с графическим интерфейсом (GUI) и поддержкой мультитач.

## Запуск

### CLI (консоль)

```bash
python -m venv venv 
source ./venv/bin/activate
pip install -e ./py-libp2p
pip install -r requirements
```

### Kivy (GUI)

```bash
pip install kivy
python hex_kivy_app.py
```


# Архитектура

