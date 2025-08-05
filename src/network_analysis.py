import osmnx as ox
import networkx as nx
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, Polygon
import yaml
import os
from geopy.distance import geodesic

def load_config():
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.yaml')
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)

def build_walking_network(bbox, city_name):
    print(f"Building network for {city_name}...")
    
    place_names = {
        'madison': 'Madison, Wisconsin, USA',
        'nyc': 'Manhattan, New York, USA'
    }
    
    place_name = place_names[city_name.lower()]

    graph = ox.graph_from_place(place_name, network_type='walk', simplify=True)
    print(f"  Downloaded {len(graph.nodes)} nodes from {place_name}")

    bbox_poly = Polygon([
        (bbox['west'], bbox['south']),
        (bbox['east'], bbox['south']),
        (bbox['east'], bbox['north']),
        (bbox['west'], bbox['north'])
    ])

    buffer = 0.009  # ~1km buffer
    expanded_poly = Polygon([
        (bbox['west'] - buffer, bbox['south'] - buffer),
        (bbox['east'] + buffer, bbox['south'] - buffer),
        (bbox['east'] + buffer, bbox['north'] + buffer),
        (bbox['west'] - buffer, bbox['north'] + buffer)
    ])

    nodes_gdf = ox.graph_to_gdfs(graph, edges=False)
    nodes_in_expanded = nodes_gdf[nodes_gdf.geometry.within(expanded_poly)]
    filtered_graph = graph.subgraph(nodes_in_expanded.index).copy()
    print(f"  Using expanded area: {len(filtered_graph.nodes)} nodes in network")

    print("  Setting walking speeds manually...")
    
    config = load_config()
    walking_speed_kph = config['analysis']['walking_speed']

    for u, v, d in filtered_graph.edges(data=True):
        length = d.get('length', 0)
        d['speed_kph'] = walking_speed_kph
        d['travel_time'] = length / (walking_speed_kph * 1000 / 3600)

    edges_with_time = [d for u, v, d in filtered_graph.edges(data=True) if 'travel_time' in d]
    print(f"  Edges with travel_time: {len(edges_with_time)} / {len(filtered_graph.edges)}")

    if edges_with_time:
        times = [d['travel_time'] for d in edges_with_time]
        lengths = [d.get('length', 0) for d in edges_with_time]
        print(f"  Travel time range: {min(times):.1f}s - {max(times):.1f}s")
        print(f"  Edge length range: {min(lengths):.1f}m - {max(lengths):.1f}m")
        print(f"  Walking speed set to: {walking_speed_kph} km/h")
    
    print(f"  Final network: {len(filtered_graph.nodes)} nodes, {len(filtered_graph.edges)} edges")
    return filtered_graph

def find_accessible_stores(graph, home_coords, stores_gdf, time_limit_min):
    if graph is None or stores_gdf.empty:
        return gpd.GeoDataFrame()
    
    config = load_config()
    walking_speed_ms = config['analysis']['walking_speed'] * 1000 / 3600
    
    home_node = ox.nearest_nodes(graph, home_coords[1], home_coords[0])

    travel_times = nx.single_source_dijkstra_path_length(
        graph, home_node, weight='travel_time'
    )
    
    print(f"    Home node: {home_node}, reachable nodes: {len(travel_times)}")
    
    accessible_stores = []
    all_store_times = []
    
    for idx, store in stores_gdf.iterrows():
        store_node = ox.nearest_nodes(graph, store.geometry.x, store.geometry.y)
        if store_node in travel_times:
            travel_time_sec = travel_times[store_node]
            travel_time_min = travel_time_sec / 60
            all_store_times.append(travel_time_min)

            if travel_time_min <= time_limit_min:
                store_data = store.to_dict()
                store_data['travel_time_min'] = travel_time_min
                store_data['network_distance_m'] = travel_time_sec * walking_speed_ms
                accessible_stores.append(store_data)
    
    if all_store_times:
        min_time = min(all_store_times)
        max_time = max(all_store_times)
        within_limit = len(accessible_stores)
        total_stores = len(all_store_times)
        print(f"    {within_limit}/{total_stores} stores within {time_limit_min} min")
        print(f"    All store times: {min_time:.1f}-{max_time:.1f} min")
    else:
        print(f"    0 stores reachable")
    
    if accessible_stores:
        return gpd.GeoDataFrame(accessible_stores, crs=stores_gdf.crs)
    else:
        return gpd.GeoDataFrame()

def calculate_isochrones(graph, home_coords, time_limits):
    if graph is None:
        return {}
    
    isochrones = {}
    home_node = ox.nearest_nodes(graph, home_coords[1], home_coords[0])
    
    for time_limit in time_limits:
        travel_times = nx.single_source_dijkstra_path_length(
            graph, home_node, cutoff=time_limit * 60, weight='travel_time'
        )
        
        reachable_nodes = list(travel_times.keys())
        node_coords = [(graph.nodes[node]['y'], graph.nodes[node]['x']) for node in reachable_nodes]
        
        isochrones[time_limit] = {
            'nodes': reachable_nodes,
            'coordinates': node_coords,
            'count': len(reachable_nodes)
        }
        
    return isochrones

def analyze_accessibility(city, home_coords, stores_gdf, time_limits):
    config = load_config()

    print(f"  Home location: ({home_coords[0]:.6f}, {home_coords[1]:.6f})")
    if not stores_gdf.empty:
        distances = []
        for idx, store in stores_gdf.iterrows():
            from geopy.distance import geodesic
            dist = geodesic(home_coords, (store.geometry.y, store.geometry.x)).meters
            distances.append(dist)
        
        min_dist = min(distances)
        max_dist = max(distances)
        avg_dist = sum(distances) / len(distances)
        print(f"  Store distances: {min_dist:.0f}m - {max_dist:.0f}m (avg: {avg_dist:.0f}m)")

        bands = [0, 500, 1000, 1500, 2000, 3000, 5000, float('inf')]
        band_counts = [0] * (len(bands) - 1)
        for dist in distances:
            for i in range(len(bands) - 1):
                if bands[i] <= dist < bands[i + 1]:
                    band_counts[i] += 1
                    break
        
        print(f"  Distance bands: ", end="")
        for i in range(len(bands) - 1):
            if band_counts[i] > 0:
                print(f"{bands[i]}-{bands[i+1] if bands[i+1] != float('inf') else '∞'}m:{band_counts[i]} ", end="")
        print()

    bbox = config['areas'][city]
    graph = build_walking_network(bbox, city)
    
    results = {}

    for time_limit in time_limits:
        print(f"  Analyzing {time_limit}-min accessibility...")
        
        accessible_stores = find_accessible_stores(graph, home_coords, stores_gdf, time_limit)

        from .hfs_score import analyze_choice_set
        choice_set = analyze_choice_set(accessible_stores)
        
        results[time_limit] = choice_set

    isochrones = calculate_isochrones(graph, home_coords, time_limits)
    results['isochrones'] = isochrones
    
    return results

def get_nearest_stores(home_coords, stores_gdf, k=5):
    if stores_gdf.empty:
        return gpd.GeoDataFrame()
    
    distances = []
    for idx, store in stores_gdf.iterrows():
        dist = geodesic(
            (home_coords[0], home_coords[1]),
            (store.geometry.y, store.geometry.x)
        ).meters
        distances.append((idx, dist))
    
    distances.sort(key=lambda x: x[1])
    top_indices = [idx for idx, dist in distances[:k]]
    
    nearest = stores_gdf.iloc[top_indices].copy()
    nearest['straight_distance_m'] = [dist for idx, dist in distances[:k]]
    
    return nearest 