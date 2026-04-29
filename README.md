# 🚀 Fuel Route Optimizer

A **Django REST API** that calculates the **most cost-efficient fuel stops** for a road trip within the USA, based on real fuel price data and vehicle constraints.

It takes a start and destination, computes the optimal route, and returns:

* Total distance
* Fuel required
* Cheapest fuel stops along the way
* Total fuel cost
* Route geometry for visualization

---

## ⚙️ Tech Stack

* **Backend:** Django 5.x + Django REST Framework
* **Routing Engine:** OSRM (Open Source Routing Machine)
* **Geocoding:** US Cities Database + Nominatim fallback
* **Frontend (Optional):** Leaflet + OpenStreetMap
* **Database:** SQLite (Django default, not used for logic)

---

## 📁 Project Structure

```
fuel-route-optimizer/
├── config/
├── routes/
│   ├── views.py
│   ├── serializers.py
│   ├── urls.py
│   ├── urls_frontend.py
│   ├── services/
│   │   ├── geocoding.py
│   │   ├── routing_service.py
│   │   ├── fuel_service.py
│   │   └── optimizer.py
│   ├── data/
│   │   ├── fuel_prices.csv
│   │   ├── us_cities.csv
│   │   └── stations.json
│   └── templates/index.html
├── tests/
├── manage.py
├── requirements.txt
└── README.md
```

---

## 🛠️ Setup & Run

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

---

## 🌐 Access

* API:
  [http://127.0.0.1:8000/api/route/]

* Demo UI:
  [http://127.0.0.1:8000/]

---

## 📡 API Usage

### Endpoint:

```
POST /api/route/
```

### Request:

```json
{
  "start_location": "Chicago, IL",
  "finish_location": "Houston, TX"
}
```

### Response (Sample):

```json
{
  "total_distance_miles": 1080.43,
  "total_fuel_cost": 312.55,
  "total_gallons": 108.04,
  "fuel_stops": [...],
  "route_geometry": [...]
}
```

---

## 🧠 How It Works

1. Geocodes input locations using local US cities database
2. Makes **only 1 API call** to OSRM for route
3. Splits route into segments (~450 miles)
4. Finds nearby fuel stations within 50 miles
5. Selects cheapest fuel station
6. Calculates total fuel cost

---

## ⚡ Performance

* Only **1 routing API call per request**
* Fast response time (~1–2 sec)
* Optimized backend logic (no repeated API calls)

---

## 📌 Assumptions

* Only USA locations supported
* Vehicle range: **500 miles**
* Mileage: **10 mpg**
* Refuel at ~450 miles
* Cheapest fuel station selected

---

## 🧪 Testing

```bash
python manage.py test
```

---

## 📬 Sample Requests

```json
{ "start_location": "Chicago, IL", "finish_location": "Houston, TX" }
{ "start_location": "New York, NY", "finish_location": "Los Angeles, CA" }
{ "start_location": "Seattle, WA", "finish_location": "Miami, FL" }
{ "start_location": "Denver, CO", "finish_location": "Boston, MA" }
```

---

## 🎯 Key Features

* Optimal fuel cost calculation
* Real-world route integration
* Clean backend architecture
* Map visualization support

---

## 👨‍💻 Author

Samar Saifi
samar72saifi@gmail.com

---

## 💯 Note

Designed with a focus on performance, minimal API usage, and real-world applicability.