"""
Generate dashboard.html from the latest analyzed weather data.

The dashboard is a static HTML file, so it can be opened directly in a browser
after this script runs.
"""

import ast
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests


BASE_DIR = Path(__file__).resolve().parent
STANDARD_AIR_DENSITY = 1.225
FORECAST_HOURS_TO_SHOW = 12


def read_excel(name):
    return pd.read_excel(BASE_DIR / name)


def parse_list(value):
    if isinstance(value, list):
        return value
    if pd.isna(value):
        return []
    return ast.literal_eval(value)


def score_air_density(air_density):
    if pd.isna(air_density):
        return None
    return round(float(air_density / STANDARD_AIR_DENSITY) * 100, 1)


def clean_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def rounded_value(value, digits):
    if pd.isna(value):
        return None
    return round(float(value), digits)


def get_meteo_lookup(endpoint):
    response = requests.get(f"https://api.meteo.lt/v1/{endpoint}", timeout=30)
    response.raise_for_status()
    return {item["code"]: item for item in response.json()}


def format_timestamp(value):
    if pd.isna(value):
        return None
    return pd.to_datetime(value).strftime("%Y-%m-%d %H:%M:%S")


def latest_observation_for_plant(analyzed_data, plant_id):
    plant_data = analyzed_data[analyzed_data["energy_plant_code"] == plant_id].copy()
    if plant_data.empty:
        return None

    plant_data["observation_time_stamp"] = pd.to_datetime(plant_data["observation_time_stamp"])
    latest = plant_data.sort_values("observation_time_stamp", ascending=False).iloc[0]

    return {
        "time": format_timestamp(latest["observation_time_stamp"]),
        "air_density": rounded_value(latest["air_density"], 4),
        "air_density_score": score_air_density(latest["air_density"]),
        "temperature": clean_value(latest["temperature"]),
        "pressure": clean_value(latest["pressure"]),
        "relative_humidity": clean_value(latest["relative_humidity"]),
    }


def forecast_for_plant(analyzed_forecast_data, plant_id):
    plant_data = analyzed_forecast_data[
        analyzed_forecast_data["energy_plant_code"] == plant_id
    ].copy()
    if plant_data.empty:
        return [], None

    plant_data["forecast_created_at"] = pd.to_datetime(plant_data["forecast_created_at"])
    plant_data["forecast_target_time"] = pd.to_datetime(plant_data["forecast_target_time"])
    latest_created_at = plant_data["forecast_created_at"].max()
    latest_forecast = plant_data[plant_data["forecast_created_at"] == latest_created_at].copy()

    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    upcoming = latest_forecast[latest_forecast["forecast_target_time"] >= now]
    if upcoming.empty:
        upcoming = latest_forecast

    upcoming = upcoming.sort_values("forecast_target_time").head(FORECAST_HOURS_TO_SHOW)

    rows = []
    for _, row in upcoming.iterrows():
        rows.append(
            {
                "time": format_timestamp(row["forecast_target_time"]),
                "air_density": rounded_value(row["air_density"], 4),
                "air_density_score": score_air_density(row["air_density"]),
                "temperature": clean_value(row["temperature"]),
                "pressure": clean_value(row["pressure"]),
                "relative_humidity": clean_value(row["relative_humidity"]),
            }
        )

    return rows, format_timestamp(latest_created_at)


def build_dashboard_data():
    input_data = read_excel("input.xlsx")
    station_mapping = read_excel("closest_weather_stations_and_places.xlsx")
    analyzed_data = read_excel("analyzed_data.xlsx")
    analyzed_forecast_data = read_excel("analyzed_forecast_data.xlsx")
    station_lookup = get_meteo_lookup("stations")
    place_lookup = get_meteo_lookup("places")

    dashboard_data = []

    for _, plant in input_data.drop_duplicates("plant_id").iterrows():
        plant_id = plant["plant_id"]
        mapping_rows = station_mapping[station_mapping["energy_plant_code"] == plant_id]
        if mapping_rows.empty:
            continue

        mapping = mapping_rows.iloc[0]
        station_codes = parse_list(mapping["possible_weather_station_codes"])
        station_distances = parse_list(mapping["possible_weather_station_distance_km"])
        station_code = station_codes[0] if station_codes else None
        station_distance = station_distances[0] if station_distances else None
        station = station_lookup.get(station_code, {})

        place_code = clean_value(mapping.get("closest_place_code"))
        place = place_lookup.get(place_code, {})

        forecast_rows, forecast_created_at = forecast_for_plant(analyzed_forecast_data, plant_id)
        forecast_scores = [
            row["air_density_score"]
            for row in forecast_rows
            if row["air_density_score"] is not None
        ]
        upcoming_score = round(sum(forecast_scores) / len(forecast_scores), 1) if forecast_scores else None

        dashboard_data.append(
            {
                "plant_id": clean_value(plant_id),
                "plant_latitude": clean_value(plant["latitude"]),
                "plant_longitude": clean_value(plant["longitude"]),
                "current_observation": latest_observation_for_plant(analyzed_data, plant_id),
                "upcoming_score": upcoming_score,
                "station_code": station_code,
                "station_name": station.get("name", station_code),
                "station_latitude": station.get("coordinates", {}).get("latitude"),
                "station_longitude": station.get("coordinates", {}).get("longitude"),
                "station_distance_km": rounded_value(station_distance, 2),
                "place_code": place_code,
                "place_name": place.get("name", place_code),
                "place_latitude": place.get("coordinates", {}).get("latitude"),
                "place_longitude": place.get("coordinates", {}).get("longitude"),
                "place_distance_km": rounded_value(mapping.get("closest_place_distance_km"), 2),
                "forecast_created_at": forecast_created_at,
                "forecast": forecast_rows,
            }
        )

    return dashboard_data


def render_dashboard(dashboard_data):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data_json = json.dumps(dashboard_data, ensure_ascii=False, indent=6, allow_nan=False)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Weather Forecast Air Density Dashboard</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <style>
    :root {{
      --bg: #f5f7f2;
      --panel: #ffffff;
      --ink: #1f2a24;
      --muted: #66756c;
      --line: #d9e1da;
      --plant: #2f7d57;
      --station: #2f5f9f;
      --place: #b06a2c;
      --good: #2f7d57;
      --mid: #c58b2a;
      --low: #b84a3a;
    }}

    * {{ box-sizing: border-box; }}

    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: Arial, Helvetica, sans-serif;
    }}

    header {{ padding: 28px 32px 18px; }}

    h1 {{ margin: 0 0 8px; font-size: 30px; }}

    .subtitle {{
      max-width: 980px;
      margin: 0;
      color: var(--muted);
      line-height: 1.5;
    }}

    .layout {{
      display: grid;
      grid-template-columns: minmax(420px, 1.1fr) minmax(380px, 0.9fr);
      gap: 20px;
      padding: 0 32px 32px;
    }}

    #map {{
      min-height: 720px;
      border: 1px solid var(--line);
      border-radius: 18px;
      overflow: hidden;
      background: #dfe8df;
    }}

    .side {{ display: flex; flex-direction: column; gap: 14px; }}

    .summary {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }}

    .metric,
    .card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 16px;
    }}

    .metric {{ padding: 14px; }}

    .metric-value {{ display: block; font-size: 22px; font-weight: 700; }}

    .metric-label {{
      display: block;
      margin-top: 4px;
      color: var(--muted);
      font-size: 12px;
    }}

    .card {{ padding: 16px; margin-bottom: 14px; }}

    .card h2 {{
      margin: 0;
      font-size: 18px;
    }}

    .card-header {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: flex-start;
      margin-bottom: 12px;
    }}

    .scores {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 12px;
    }}

    .score {{
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 10px;
      background: #fafcf9;
    }}

    .score strong {{
      display: block;
      font-size: 22px;
    }}

    .score span {{
      display: block;
      color: var(--muted);
      font-size: 12px;
      margin-top: 3px;
    }}

    .score-good strong {{ color: var(--good); }}
    .score-mid strong {{ color: var(--mid); }}
    .score-low strong {{ color: var(--low); }}

    .meta {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-bottom: 12px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.35;
    }}

    .tag {{
      display: inline-block;
      margin-top: 3px;
      padding: 3px 7px;
      border-radius: 999px;
      background: #edf2ee;
      color: var(--ink);
      font-size: 12px;
    }}

    .forecast-row {{
      display: grid;
      grid-template-columns: 94px 1fr 82px;
      gap: 10px;
      align-items: center;
      margin: 7px 0;
      font-size: 12px;
    }}

    .bar-track {{
      height: 9px;
      border-radius: 999px;
      background: #e8eee8;
      overflow: hidden;
    }}

    .bar {{
      height: 100%;
      border-radius: 999px;
      background: var(--plant);
    }}

    .forecast-chart {{
      width: 100%;
      height: 130px;
      margin: 8px 0 12px;
      border: 1px solid var(--line);
      border-radius: 14px;
      background: #fbfdfb;
    }}

    .chart-grid {{
      stroke: #e1e8e2;
      stroke-width: 1;
    }}

    .chart-line {{
      fill: none;
      stroke: var(--plant);
      stroke-width: 3;
      stroke-linecap: round;
      stroke-linejoin: round;
    }}

    .chart-point {{
      fill: var(--panel);
      stroke: var(--plant);
      stroke-width: 2;
    }}

    .chart-label {{
      fill: var(--muted);
      font-size: 10px;
    }}

    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      padding: 12px 14px;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 16px;
      color: var(--muted);
      font-size: 13px;
    }}

    .dot {{
      display: inline-block;
      width: 10px;
      height: 10px;
      margin-right: 5px;
      border-radius: 50%;
      vertical-align: -1px;
    }}

    .plant-dot,
    .station-dot,
    .place-dot {{
      width: 16px;
      height: 16px;
      border: 2px solid white;
      border-radius: 50%;
    }}

    .plant-dot {{ background: var(--plant); }}
    .station-dot {{ background: var(--station); }}
    .place-dot {{ background: var(--place); }}

    .source {{
      color: var(--muted);
      font-size: 12px;
      line-height: 1.45;
    }}

    @media (max-width: 980px) {{
      .layout {{ grid-template-columns: 1fr; }}
      #map {{ min-height: 520px; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>Air Density Score Near Energy Plants</h1>
    <p class="subtitle">
      Scores compare calculated air density with standard sea-level air density
      of 1.225 kg/m3. A score of 100 is standard; higher is better for wind power
      potential. Generated at {generated_at}.
    </p>
  </header>

  <main class="layout">
    <section>
      <div id="map" aria-label="Map of Lithuania with energy plants, weather stations, and forecast places"></div>
    </section>

    <aside class="side">
      <div class="summary" id="summary"></div>
      <div class="legend">
        <span><span class="dot" style="background: var(--plant);"></span>Energy plant</span>
        <span><span class="dot" style="background: var(--station);"></span>Weather station</span>
        <span><span class="dot" style="background: var(--place);"></span>Forecast place</span>
      </div>
      <div id="cards"></div>
      <p class="source">
        Source files: input.xlsx, closest_weather_stations_and_places.xlsx, analyzed_data.xlsx,
        analyzed_forecast_data.xlsx. Current score uses the latest analyzed observation;
        upcoming score averages the next forecast rows shown for each plant.
      </p>
    </aside>
  </main>

  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const dashboardData = {data_json};

    const colors = {{
      plant: "#2f7d57",
      station: "#2f5f9f",
      place: "#b06a2c"
    }};

    function markerIcon(className) {{
      return L.divIcon({{
        className: "",
        html: `<div class="${{className}}"></div>`,
        iconSize: [16, 16],
        iconAnchor: [8, 8]
      }});
    }}

    function shortTime(value) {{
      if (!value) return "n/a";
      const date = new Date(value.replace(" ", "T") + "Z");
      return date.toLocaleString([], {{ month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }});
    }}

    function scoreClass(score) {{
      if (score === null || score === undefined) return "";
      if (score >= 100) return "score-good";
      if (score >= 97) return "score-mid";
      return "score-low";
    }}

    function formatScore(score) {{
      return score === null || score === undefined ? "n/a" : score.toFixed(1);
    }}

    function forecastScoreChart(rows) {{
      const scores = rows
        .map((row) => row.air_density_score)
        .filter((score) => score !== null && score !== undefined);

      if (!scores.length) {{
        return "<p class='source'>No forecast score chart available.</p>";
      }}

      const width = 360;
      const height = 130;
      const padding = 26;
      const minScore = Math.floor(Math.min(...scores) - 1);
      const maxScore = Math.ceil(Math.max(...scores) + 1);
      const range = maxScore - minScore || 1;

      const points = rows.map((row, index) => {{
        const x = padding + (index * (width - padding * 2)) / Math.max(rows.length - 1, 1);
        const score = row.air_density_score ?? minScore;
        const y = height - padding - ((score - minScore) / range) * (height - padding * 2);
        return {{ x, y, score, time: row.time }};
      }});

      const polyline = points.map((point) => `${{point.x.toFixed(1)}},${{point.y.toFixed(1)}}`).join(" ");
      const circles = points.map((point) => `
        <circle class="chart-point" cx="${{point.x.toFixed(1)}}" cy="${{point.y.toFixed(1)}}" r="3">
          <title>${{shortTime(point.time)}}: ${{formatScore(point.score)}}</title>
        </circle>
      `).join("");
      const labelStep = Math.max(1, Math.ceil(points.length / 4));
      const timeLabels = points.map((point, index) => {{
        if (index % labelStep !== 0 && index !== points.length - 1) {{
          return "";
        }}

        return `
          <text class="chart-label" x="${{point.x.toFixed(1)}}" y="${{height - 5}}" text-anchor="middle">
            ${{shortTime(point.time)}}
          </text>
        `;
      }}).join("");

      return `
        <svg class="forecast-chart" viewBox="0 0 ${{width}} ${{height}}" role="img" aria-label="Forecast score chart">
          <line class="chart-grid" x1="${{padding}}" y1="${{padding}}" x2="${{width - padding}}" y2="${{padding}}"></line>
          <line class="chart-grid" x1="${{padding}}" y1="${{height - padding - 10}}" x2="${{width - padding}}" y2="${{height - padding - 10}}"></line>
          <text class="chart-label" x="${{padding}}" y="15">${{maxScore}}</text>
          <text class="chart-label" x="${{padding}}" y="${{height - 28}}">${{minScore}}</text>
          <polyline class="chart-line" points="${{polyline}}"></polyline>
          ${{circles}}
          ${{timeLabels}}
        </svg>
      `;
    }}

    const map = L.map("map", {{ scrollWheelZoom: true }}).setView([55.7, 23.8], 7);
    L.tileLayer("https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
      maxZoom: 18,
      attribution: "&copy; OpenStreetMap contributors"
    }}).addTo(map);

    const bounds = [];

    dashboardData.forEach((item) => {{
      const plantLatLng = [item.plant_latitude, item.plant_longitude];
      const stationLatLng = [item.station_latitude, item.station_longitude];
      const placeLatLng = [item.place_latitude, item.place_longitude];

      bounds.push(plantLatLng);

      L.marker(plantLatLng, {{ icon: markerIcon("plant-dot") }})
        .addTo(map)
        .bindPopup(`<strong>${{item.plant_id}}</strong><br>Current score: ${{formatScore(item.current_observation?.air_density_score)}}<br>Upcoming score: ${{formatScore(item.upcoming_score)}}`);

      if (item.station_latitude && item.station_longitude) {{
        bounds.push(stationLatLng);
        L.marker(stationLatLng, {{ icon: markerIcon("station-dot") }})
          .addTo(map)
          .bindPopup(`<strong>${{item.station_name}}</strong><br>${{item.station_code}}<br>${{item.station_distance_km}} km from plant`);
        L.polyline([plantLatLng, stationLatLng], {{ color: colors.station, weight: 2, opacity: 0.65, dashArray: "5,7" }}).addTo(map);
      }}

      if (item.place_latitude && item.place_longitude) {{
        bounds.push(placeLatLng);
        L.marker(placeLatLng, {{ icon: markerIcon("place-dot") }})
          .addTo(map)
          .bindPopup(`<strong>${{item.place_name}}</strong><br>${{item.place_code}}<br>${{item.place_distance_km}} km from plant`);
        L.polyline([plantLatLng, placeLatLng], {{ color: colors.place, weight: 2, opacity: 0.75 }}).addTo(map);
      }}
    }});

    if (bounds.length) {{
      map.fitBounds(bounds, {{ padding: [40, 40] }});
    }}

    const currentScores = dashboardData
      .map((item) => item.current_observation?.air_density_score)
      .filter((value) => value !== null && value !== undefined);
    const upcomingScores = dashboardData
      .map((item) => item.upcoming_score)
      .filter((value) => value !== null && value !== undefined);
    const avg = (values) => values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;

    document.getElementById("summary").innerHTML = `
      <div class="metric">
        <span class="metric-value">${{dashboardData.length}}</span>
        <span class="metric-label">Energy plants</span>
      </div>
      <div class="metric">
        <span class="metric-value">${{formatScore(avg(currentScores))}}</span>
        <span class="metric-label">Avg current score</span>
      </div>
      <div class="metric">
        <span class="metric-value">${{formatScore(avg(upcomingScores))}}</span>
        <span class="metric-label">Avg upcoming score</span>
      </div>
    `;

    const cards = document.getElementById("cards");

    dashboardData.forEach((item) => {{
      const current = item.current_observation;
      const card = document.createElement("section");
      card.className = "card";

      const rows = item.forecast.map((row) => {{
        const pct = Math.max(0, Math.min(125, row.air_density_score || 0));
        return `
          <div class="forecast-row">
            <span>${{shortTime(row.time)}}</span>
            <span class="bar-track"><span class="bar" style="width: ${{Math.max(8, pct / 1.25).toFixed(1)}}%;"></span></span>
            <strong>${{formatScore(row.air_density_score)}}</strong>
          </div>
        `;
      }}).join("");

      card.innerHTML = `
        <div class="card-header">
          <h2>${{item.plant_id}}</h2>
        </div>
        <div class="scores">
          <div class="score ${{scoreClass(current?.air_density_score)}}">
            <strong>${{formatScore(current?.air_density_score)}}</strong>
            <span>Current score</span>
          </div>
          <div class="score ${{scoreClass(item.upcoming_score)}}">
            <strong>${{formatScore(item.upcoming_score)}}</strong>
            <span>Upcoming score</span>
          </div>
        </div>
        <div class="meta">
          <div>
            Latest observation<br>
            <span class="tag">${{current?.time || "n/a"}}</span>
          </div>
          <div>
            Current air density<br>
            <span class="tag">${{current?.air_density?.toFixed(4) || "n/a"}} kg/m3</span>
          </div>
          <div>
            Closest station<br>
            <span class="tag">${{item.station_name}} (${{item.station_distance_km ?? "n/a"}} km)</span>
          </div>
          <div>
            Closest forecast place<br>
            <span class="tag">${{item.place_name}} (${{item.place_distance_km ?? "n/a"}} km)</span>
          </div>
          <div>
            Forecast created<br>
            <span class="tag">${{item.forecast_created_at || "n/a"}}</span>
          </div>
          <div>
            Forecast rows shown<br>
            <span class="tag">${{item.forecast.length}}</span>
          </div>
        </div>
        <div aria-label="Upcoming air density scores">
          ${{forecastScoreChart(item.forecast)}}
          ${{rows || "<p class='source'>No forecast rows available.</p>"}}
        </div>
      `;

      cards.appendChild(card);
    }});
  </script>
</body>
</html>
"""


def main():
    dashboard_data = build_dashboard_data()
    output_path = BASE_DIR / "dashboard.html"
    output_path.write_text(render_dashboard(dashboard_data), encoding="utf-8")
    print(f"Dashboard updated: {output_path}")


if __name__ == "__main__":
    main()
