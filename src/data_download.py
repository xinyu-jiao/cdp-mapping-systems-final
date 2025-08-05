import requests
import geopandas as gpd
from shapely.geometry import Point, Polygon
import yaml
import os

def load_config():
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.yaml')
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)

def build_overpass_query(bbox, city_name):
    query = f"""
    [out:json][timeout:180];
    (
      node["shop"~"supermarket|grocery|convenience|organic|health_food"]({bbox['south']},{bbox['west']},{bbox['north']},{bbox['east']});
      way["shop"~"supermarket|grocery|convenience|organic|health_food"]({bbox['south']},{bbox['west']},{bbox['north']},{bbox['east']});
    );
    (._;>;);
    out body;
    """
    return query

def parse_overpass_result(data, city_name):
    pois = []
    nodes = {node['id']: node for node in data.get('elements', []) if node['type'] == 'node'}
    
    for element in data.get('elements', []):
        if element['type'] == 'node' and 'tags' in element:
            tags = element['tags']
            store_type = _determine_store_type(tags)
                
            poi_data = {
                'name': tags.get('name', 'Unknown'),
                'store_type': store_type,
                'geometry': Point(element['lon'], element['lat']),
                'city': city_name,
                'hours': tags.get('opening_hours', ''),
                'organic': 'organic' in tags.get('shop', '').lower() or tags.get('organic', '') == 'yes',
                'snap_wic': 'yes' in tags.get('payment:snap', '').lower(),
                'building_area': 0,
                'shop_tag': tags.get('shop', ''),
                'brand': tags.get('brand', ''),
                'operator': tags.get('operator', '')
            }
            pois.append(poi_data)
            
        elif element['type'] == 'way' and 'tags' in element:
            tags = element['tags']
            if 'nodes' in element and element['nodes']:
                store_type = _determine_store_type(tags)
                first_node = nodes.get(element['nodes'][0])
                if first_node:
                    poi_data = {
                        'name': tags.get('name', 'Unknown'),
                        'store_type': store_type,
                        'geometry': Point(first_node['lon'], first_node['lat']),
                        'city': city_name,
                        'hours': tags.get('opening_hours', ''),
                        'organic': 'organic' in tags.get('shop', '').lower() or tags.get('organic', '') == 'yes',
                        'snap_wic': 'yes' in tags.get('payment:snap', '').lower(),
                        'building_area': 100,
                        'shop_tag': tags.get('shop', ''),
                        'brand': tags.get('brand', ''),
                        'operator': tags.get('operator', '')
                    }
                    pois.append(poi_data)
    
    if pois:
        gdf = gpd.GeoDataFrame(pois, crs='EPSG:4326')
        print(f"  Found {len(gdf)} stores")
        return gdf
    else:
        return gpd.GeoDataFrame(columns=['name', 'store_type', 'geometry', 'city', 'hours', 'organic', 'snap_wic', 'building_area', 'shop_tag', 'brand', 'operator'], crs='EPSG:4326')

def _determine_store_type(tags):
    """Determine store type from OSM tags"""
    shop = tags.get('shop', '').lower()
    
    if 'supermarket' in shop:
        return 'supermarket'
    elif 'grocery' in shop:
        return 'grocery'  
    elif 'organic' in shop or 'health_food' in shop:
        return 'organic'
    elif 'convenience' in shop:
        return 'convenience'
    else:
        return 'other'

def download_food_pois(city, bbox, config):
    """Download food POIs for a specific city"""
    print(f"Downloading {city} POIs...")
    
    query = build_overpass_query(bbox, city)
    
    response = requests.post(
        config['osm']['overpass_url'],
        data=query,
        timeout=config['osm']['timeout']
    )
    response.raise_for_status()
    data = response.json()
    
    gdf = parse_overpass_result(data, city)
    return gdf

def download_data():
    """Download food POI data"""
    config = load_config()
    os.makedirs(config['paths']['data_dir'], exist_ok=True)
    
    # Download Madison POIs
    madison_pois = download_food_pois('madison', config['areas']['madison'], config)
    madison_pois.to_file(config['paths']['madison_pois'], driver='GeoJSON')
    
    # Download NYC POIs  
    nyc_pois = download_food_pois('nyc', config['areas']['nyc'], config)
    nyc_pois.to_file(config['paths']['nyc_pois'], driver='GeoJSON')
    
    return madison_pois, nyc_pois

if __name__ == "__main__":
    download_data() 