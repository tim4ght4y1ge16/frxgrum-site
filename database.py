import os

# Ключ, которым админ-панель (.py) подтверждает свои запросы к /admin/* эндпоинтам.
# ВАЖНО: смени это значение на свой секретный ключ перед использованием,
# и укажи такой же ключ в admin_panel/config.py
ADMIN_API_KEY = os.environ.get("FRXGRUM_ADMIN_KEY", "smeni-etot-kluch-123456")

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Длительности премиума в днях. "forever" обрабатывается отдельно.
PREMIUM_DURATIONS = {
    "1d": 1,
    "3d": 3,
    "7d": 7,
    "14d": 14,
    "30d": 30,
    "60d": 60,
    "90d": 90,
    "120d": 120,
    "180d": 180,
    "240d": 240,
}
