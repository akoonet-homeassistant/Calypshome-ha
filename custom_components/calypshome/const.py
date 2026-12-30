"""Constantes pour l'integration Calyps'HOME."""

DOMAIN = "calypshome"

BASE_URL = "https://calypshome.avidsen.one"
LOGIN_PATH = "/services/dain/login"
OBJECTS_PATH = "/services/durin/my/objects"

CONF_LOGIN = "login"
CONF_PASSWORD = "password"

# Facultatif : deviceID deja connu d'Avidsen. Le nombre d'appareils par compte est
# limite ; reutiliser le sien evite d'en declarer un de plus.
CONF_DEVICE_ID = "device_id"

# Mode de pilotage. Absent des entrees creees avant la version locale : cloud.
CONF_MODE = "mode"
MODE_CLOUD = "cloud"
MODE_LOCAL = "local"
LOCAL_TITLE = "Local (USB)"

# Mode local : port de la cle USB et volets associes, [{id, name, channel}].
CONF_PORT = "port"
CONF_SHUTTERS = "shutters"

# Temps de course par defaut (secondes) pour estimer la position.
DEFAULT_TRAVEL_TIME = 20
MIN_TRAVEL_TIME = 3
MAX_TRAVEL_TIME = 120

# Cle d'options : dict {object_id: {"open": secondes, "close": secondes}}
CONF_TRAVEL_TIMES = "travel_times"

# Type d'objet correspondant a un volet roulant Profalux.
SHUTTER_TYPE = "Rolling_Shutter_Profalux"

# Rappel de la position favorite memorisee dans le moteur.
FAVORITE_ACTION = "FAV_CALL_1"
DEFAULT_FAVORITE = 10
