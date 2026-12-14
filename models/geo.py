"""Гео-утилиты: расстояние между точками и до университетов."""
import numpy as np
import pandas as pd

BISHKEK_CENTER = (42.8746, 74.6033)


def haversine_km(lat1, lon1, lat2, lon2):
    """Расстояние по прямой (по поверхности Земли) в км. Работает и с массивами."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def add_geo_features(listings: pd.DataFrame, universities: pd.DataFrame) -> pd.DataFrame:
    """Добавляет расстояние до центра и до ближайшего университета."""
    df = listings.copy()
    df["dist_center_km"] = haversine_km(df.lat, df.lon, *BISHKEK_CENTER)
    dists = np.column_stack([haversine_km(df.lat, df.lon, u.lat, u.lon) for u in universities.itertuples()])
    df["dist_uni_km"] = dists.min(axis=1)
    return df
