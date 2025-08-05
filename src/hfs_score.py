import numpy as np
import pandas as pd
import yaml
import os
from collections import Counter
import math

def load_config():
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.yaml')
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)

def calculate_hfs(stores_gdf):
    if stores_gdf.empty:
        return stores_gdf
    
    config = load_config()
    weights = config['hfs_weights']
    scores = config['store_scores']
    
    stores = stores_gdf.copy()

    stores['type_score'] = stores['store_type'].map(scores).fillna(5)

    if 'building_area' in stores.columns:
        max_area = stores['building_area'].quantile(0.95) if stores['building_area'].max() > 0 else 1
        stores['size_score'] = np.clip(stores['building_area'] / max_area * 10, 0, 10)
    else:
        stores['size_score'] = 5

    stores['hours_score'] = stores['hours'].apply(_score_hours)

    stores['organic_score'] = stores['organic'].astype(int) * 10

    stores['snap_score'] = stores['snap_wic'].astype(int) * 10

    stores['hfs'] = (
        stores['type_score'] * weights['store_type'] +
        stores['size_score'] * weights['size_proxy'] +
        stores['hours_score'] * weights['hours'] +
        stores['organic_score'] * weights['organic'] +
        stores['snap_score'] * weights['snap_wic']
    )
    
    return stores

def _score_hours(hours_str):
    if not hours_str or hours_str == '':
        return 5
    
    hours_str = hours_str.lower()

    if '24/7' in hours_str or 'always' in hours_str:
        return 10

    days = ['mo', 'tu', 'we', 'th', 'fr', 'sa', 'su']
    days_count = sum(1 for day in days if day in hours_str)

    if days_count >= 6:
        return 8
    elif days_count >= 4:
        return 6
    elif days_count >= 2:
        return 4
    else:
        return 2

def calculate_shannon_diversity(stores_gdf):
    if stores_gdf.empty:
        return 0

    type_counts = Counter(stores_gdf['store_type'])
    total = len(stores_gdf)

    diversity = 0
    for count in type_counts.values():
        if count > 0:
            proportion = count / total
            diversity -= proportion * math.log2(proportion)
    
    return diversity

def analyze_choice_set(stores_gdf):
    if stores_gdf.empty:
        return {
            'total_stores': 0,
            'mean_hfs': 0,
            'median_hfs': 0,
            'diversity_index': 0,
            'store_types': {}
        }

    stores = calculate_hfs(stores_gdf)

    total_stores = len(stores)
    mean_hfs = stores['hfs'].mean()
    median_hfs = stores['hfs'].median()

    type_counts = stores['store_type'].value_counts()
    total = type_counts.sum()
    diversity = 0
    
    for count in type_counts:
        if count > 0:
            p = count / total
            diversity -= p * math.log(p)

    store_types = type_counts.to_dict()
    
    return {
        'total_stores': total_stores,
        'mean_hfs': mean_hfs,
        'median_hfs': median_hfs,
        'diversity_index': diversity,
        'store_types': store_types
    }
