import pandas as pd
import geopandas as gpd
import numpy as np
import yaml
import os
from .network_analysis import analyze_accessibility
from .hfs_score import analyze_choice_set

def load_config():
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.yaml')
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)

def load_data():
    config = load_config()

    madison_pois = gpd.read_file(config['paths']['madison_pois'])
    nyc_pois = gpd.read_file(config['paths']['nyc_pois'])

    madison_visits = None
    if os.path.exists(config['paths']['madison_visits']):
        madison_visits = gpd.read_file(config['paths']['madison_visits'])
    
    print(f"Loaded {len(madison_pois)} Madison stores, {len(nyc_pois)} NYC stores")
    
    return madison_pois, nyc_pois, madison_visits

def calculate_inequality_metrics(city_results):
    metrics = {}
    
    for time_limit, data in city_results.items():
        if time_limit == 'isochrones':
            continue

        total_stores = data.get('total_stores', 0)
        mean_hfs = data.get('mean_hfs', 0)
        diversity = data.get('diversity_index', 0)
        
        metrics[time_limit] = {
            'total_stores': total_stores,
            'mean_hfs': mean_hfs,
            'diversity_index': diversity
        }
    
    return metrics

def compare_cities(madison_results, nyc_results):
    comparison = {}
    
    for time_limit in [10, 15, 20]:
        madison_data = madison_results.get(time_limit, {})
        nyc_data = nyc_results.get(time_limit, {})

        madison_metrics = {
            'total_stores': madison_data.get('total_stores', 0),
            'mean_hfs': madison_data.get('mean_hfs', 0),
            'diversity': madison_data.get('diversity_index', 0)
        }
        
        nyc_metrics = {
            'total_stores': nyc_data.get('total_stores', 0),
            'mean_hfs': nyc_data.get('mean_hfs', 0),
            'diversity': nyc_data.get('diversity_index', 0)
        }

        comparison[time_limit] = {
            'madison': madison_metrics,
            'nyc': nyc_metrics,
            'ratios': {
                'store_ratio': madison_metrics['total_stores'] / max(nyc_metrics['total_stores'], 1),
                'hfs_ratio': madison_metrics['mean_hfs'] / max(nyc_metrics['mean_hfs'], 1),
                'diversity_ratio': madison_metrics['diversity'] / max(nyc_metrics['diversity'], 1)
            },
            'gaps': {
                'store_gap': madison_metrics['total_stores'] - nyc_metrics['total_stores'],
                'hfs_gap': madison_metrics['mean_hfs'] - nyc_metrics['mean_hfs'],
                'diversity_gap': madison_metrics['diversity'] - nyc_metrics['diversity']
            }
        }
    
    return comparison

def analyze_actual_vs_potential(madison_visits, madison_results):
    if madison_visits is None or madison_visits.empty:
        return {
            'analysis': 'No visit data available',
            'visited_stores': 0,
            'accessible_stores': {},
            'utilization_rate': {}
        }
    
    visited_stores = len(madison_visits)
    utilization = {}
    accessible_counts = {}
    
    for time_limit in [10, 15, 20]:
        accessible_count = madison_results.get(time_limit, {}).get('total_stores', 0)
        accessible_counts[time_limit] = accessible_count
        
        if accessible_count > 0:
            utilization[time_limit] = (visited_stores / accessible_count) * 100
        else:
            utilization[time_limit] = 0
    
    return {
        'analysis': 'Actual vs potential comparison',
        'visited_stores': visited_stores,
        'accessible_stores': accessible_counts,
        'utilization_rate': utilization
    }

def run_comparison():
    print("Starting analysis...")

    madison_pois, nyc_pois, madison_visits = load_data()
    
    if madison_pois.empty and nyc_pois.empty:
        print("No POI data available")
        return None
    
    config = load_config()
    time_limits = config['analysis']['time_thresholds']

    madison_home = (config['homes']['madison']['lat'], config['homes']['madison']['lon'])
    nyc_home = (config['homes']['nyc']['lat'], config['homes']['nyc']['lon'])
    
    results = {}

    if not madison_pois.empty:
        print("Analyzing Madison...")
        madison_results = analyze_accessibility('madison', madison_home, madison_pois, time_limits)
        results['madison'] = madison_results

    if not nyc_pois.empty:
        print("Analyzing NYC...")
        nyc_results = analyze_accessibility('nyc', nyc_home, nyc_pois, time_limits)
        results['nyc'] = nyc_results

    if 'madison' in results and 'nyc' in results:
        comparison = compare_cities(results['madison'], results['nyc'])
        results['comparison'] = comparison

    if 'madison' in results:
        visit_analysis = analyze_actual_vs_potential(madison_visits, results['madison'])
        results['visit_analysis'] = visit_analysis
    
    print("Analysis complete")
    return results

def generate_summary_report(results):
    if not results:
        return "No results available"
    
    report = ["=== FOOD ACCESSIBILITY COMPARISON REPORT ===\n"]

    if 'madison' in results:
        report.append("MADISON DOWNTOWN:")
        for time_limit in [10, 15, 20]:
            data = results['madison'].get(time_limit, {})
            report.append(f"  {time_limit} min: {data.get('total_stores', 0)} stores, "
                         f"HFS={data.get('mean_hfs', 0):.1f}, "
                         f"Diversity={data.get('diversity_index', 0):.2f}")
        report.append("")

    if 'nyc' in results:
        report.append("MANHATTAN:")
        for time_limit in [10, 15, 20]:
            data = results['nyc'].get(time_limit, {})
            report.append(f"  {time_limit} min: {data.get('total_stores', 0)} stores, "
                         f"HFS={data.get('mean_hfs', 0):.1f}, "
                         f"Diversity={data.get('diversity_index', 0):.2f}")
        report.append("")

    if 'comparison' in results:
        report.append("COMPARISON (Madison vs Manhattan):")
        for time_limit in [10, 15, 20]:
            comp = results['comparison'].get(time_limit, {}).get('ratios', {})
            report.append(f"  {time_limit} min ratios - "
                         f"Stores: {comp.get('store_ratio', 0):.2f}, "
                         f"HFS: {comp.get('hfs_ratio', 0):.2f}, "
                         f"Diversity: {comp.get('diversity_ratio', 0):.2f}")
        report.append("")

    if 'visit_analysis' in results:
        visit_data = results['visit_analysis']
        if visit_data.get('visited_stores', 0) > 0:
            report.append("ACTUAL VS POTENTIAL (Madison):")
            report.append(f"  Visited stores: {visit_data['visited_stores']}")
            for time_limit in [10, 15, 20]:
                accessible = visit_data['accessible_stores'].get(time_limit, 0)
                utilization = visit_data['utilization_rate'].get(time_limit, 0)
                report.append(f"  {time_limit} min: {accessible} accessible, "
                             f"utilization rate: {utilization:.1f}%")
    
    return "\n".join(report)

if __name__ == "__main__":
    results = run_comparison()
    if results:
        print(generate_summary_report(results)) 