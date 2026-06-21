import requests
from datetime import datetime
from flask import Flask, jsonify, render_template, request, send_from_directory

# Instantiate Flask serving from current directory
app = Flask(__name__, template_folder='.', static_folder='.')

WEATHER_CODE_MAP = {
    0: ("Clear", "sun"),
    1: ("Mainly clear", "sun"),
    2: ("Partly cloudy", "cloud-sun"),
    3: ("Overcast", "cloud"),
    45: ("Fog", "cloud-fog"),
    48: ("Fog", "cloud-fog"),
    51: ("Light drizzle", "cloud-drizzle"),
    53: ("Drizzle", "cloud-drizzle"),
    55: ("Heavy drizzle", "cloud-rain"),
    56: ("Freezing drizzle", "cloud-snow"),
    57: ("Freezing drizzle", "cloud-snow"),
    61: ("Rain", "cloud-rain"),
    63: ("Rain", "cloud-rain"),
    65: ("Heavy rain", "cloud-rain"),
    66: ("Freezing rain", "cloud-snow"),
    67: ("Freezing rain", "cloud-snow"),
    71: ("Snow", "cloud-snow"),
    73: ("Snow", "cloud-snow"),
    75: ("Heavy snow", "cloud-snow"),
    77: ("Snow grains", "cloud-snow"),
    80: ("Showers", "cloud-rain"),
    81: ("Showers", "cloud-rain"),
    82: ("Heavy showers", "cloud-rain"),
    85: ("Snow showers", "cloud-snow"),
    86: ("Heavy snow showers", "cloud-snow"),
    95: ("Thunderstorm", "cloud-lightning"),
    96: ("Thunderstorm", "cloud-lightning"),
    99: ("Thunderstorm", "cloud-lightning"),
}


def format_date(date_str):
    try:
        current = datetime.fromisoformat(date_str)
        return current.strftime('%A, %B %d')
    except Exception:
        return date_str


def format_short_day(date_str):
    try:
        dt = datetime.fromisoformat(date_str)
        return dt.strftime('%a')
    except Exception:
        return date_str


def get_weather_description(code):
    return WEATHER_CODE_MAP.get(code, ("Clear", "sun"))[0]


def get_weather_icon(code):
    return WEATHER_CODE_MAP.get(code, ("Clear", "sun"))[1]


def lookup_hourly(hourly, current_time, key):
    times = hourly.get('time', [])
    values = hourly.get(key, [])
    if not times or not values:
        return None
    try:
        index = times.index(current_time)
        return values[index]
    except ValueError:
        return values[0]


def build_weather_payload(city):
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=en&format=json"
    geo_response = requests.get(geo_url, timeout=10)
    geo_response.raise_for_status()
    geo_data = geo_response.json()

    results = geo_data.get('results')
    if not results:
        return None, f"City '{city}' not found. Please check spelling."

    location = results[0]
    lat = location['latitude']
    lon = location['longitude']
    city_name = location['name']
    country = location.get('country', '')
    admin1 = location.get('admin1', '')

    weather_url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        f"&current_weather=true"
        f"&hourly=relativehumidity_2m,pressure_msl,wind_speed_10m,apparent_temperature"
        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,uv_index_max"
        f"&timezone=auto"
    )

    weather_response = requests.get(weather_url, timeout=10)
    weather_response.raise_for_status()
    weather_data = weather_response.json()

    current = weather_data.get('current_weather', {})
    if not current:
        return None, "Weather service returned no current weather data."

    hourly = weather_data.get('hourly', {})
    daily = weather_data.get('daily', {})

    current_time = current.get('time')
    humidity = lookup_hourly(hourly, current_time, 'relativehumidity_2m')
    pressure = lookup_hourly(hourly, current_time, 'pressure_msl')
    wind_speed = lookup_hourly(hourly, current_time, 'wind_speed_10m')
    feels_like = lookup_hourly(hourly, current_time, 'apparent_temperature')

    weather_code = int(current.get('weathercode', 0))
    description = get_weather_description(weather_code)
    icon = get_weather_icon(weather_code)

    forecast_items = []
    forecast_dates = daily.get('time', [])
    forecast_codes = daily.get('weather_code', [])
    forecast_max = daily.get('temperature_2m_max', [])
    forecast_min = daily.get('temperature_2m_min', [])

    for idx in range(min(5, len(forecast_dates))):
        forecast_items.append({
            'day': format_short_day(forecast_dates[idx]),
            'icon': get_weather_icon(int(forecast_codes[idx])) if idx < len(forecast_codes) else 'cloud',
            'max': round(forecast_max[idx]) if idx < len(forecast_max) else None,
            'min': round(forecast_min[idx]) if idx < len(forecast_min) else None,
        })

    payload = {
        'location': {
            'name': city_name,
            'country': country,
            'region': admin1,
            'latitude': lat,
            'longitude': lon,
        },
        'current': {
            'temperature': round(current.get('temperature', 0)),
            'description': description,
            'icon': icon,
            'date': format_date(current_time),
            'humidity': round(humidity) if humidity is not None else None,
            'pressure': round(pressure) if pressure is not None else None,
            'wind_speed': round(wind_speed, 1) if wind_speed is not None else None,
            'apparent_temperature': round(feels_like) if feels_like is not None else round(current.get('temperature', 0)),
        },
        'daily': {
            'max': round(daily.get('temperature_2m_max', [0])[0]) if daily.get('temperature_2m_max') else None,
            'min': round(daily.get('temperature_2m_min', [0])[0]) if daily.get('temperature_2m_min') else None,
            'uv_index_max': round(daily.get('uv_index_max', [0])[0]) if daily.get('uv_index_max') else None,
            'forecast': forecast_items,
        },
    }

    return payload, None

@app.route('/')
def index():
    query = request.args.get('city', '').strip()
    weather_data = None
    error = None

    if query:
        try:
            weather_data, error = build_weather_payload(query)
        except Exception as exc:
            error = f"Unable to retrieve weather: {str(exc)}"

    return render_template('index.html', weather=weather_data, error=error, query=query)

@app.route('/<path:path>')
def send_static(path):
    if path in ['app.py', 'app.pyc']:
        return "Forbidden", 403
    return send_from_directory('.', path)

@app.route('/api/weather')
def get_weather_api():
    city = request.args.get('city')
    if not city:
        return jsonify({'error': 'City parameter is required'}), 400

    try:
        weather_data, error = build_weather_payload(city)
    except Exception as exc:
        return jsonify({'error': f"Unable to retrieve weather: {str(exc)}"}), 500

    if error:
        return jsonify({'error': error}), 404

    return jsonify(weather_data)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
