import numpy as np
import rasterio
from rasterio.features import shapes
import tensorflow as tf
import geopandas as gpd
from shapely.geometry import shape
import json

# --- 1. The Model Architecture (Simplified U-Net) ---
def build_unet(input_shape=(256, 256, 3)):
    inputs = tf.keras.layers.Input(input_shape)
    # Encoder
    c1 = tf.keras.layers.Conv2D(16, (3, 3), activation='relu', padding='same')(inputs)
    p1 = tf.keras.layers.MaxPooling2D((2, 2))(c1)
    # Decoder
    u2 = tf.keras.layers.UpSampling2D((2, 2))(p1)
    outputs = tf.keras.layers.Conv2D(1, (1, 1), activation='sigmoid')(u2)
    
    return tf.keras.Model(inputs, outputs)

# --- 2. Image Processing & Geospatial Mapping ---
def analyze_region(image_path, model):
    with rasterio.open(image_path) as src:
        img_data = src.read([1, 2, 3]) # Read RGB bands
        img_data = np.moveaxis(img_data, 0, -1) # Convert to (H, W, C)
        transform = src.transform
        crs = src.crs

    # Preprocess (Resize/Normalize)
    input_tensor = tf.image.resize(img_data, (256, 256)) / 255.0
    input_tensor = np.expand_dims(input_tensor, axis=0)

    # Predict forest mask
    prediction = model.predict(input_tensor)[0]
    mask = (prediction > 0.5).astype(np.uint8)

    # Convert pixel mask back to geospatial polygons
    # We resize mask back to original size for accuracy
    mask_resized = tf.image.resize(mask, (img_data.shape[0], img_data.shape[1]), method='nearest').numpy().astype(np.uint8)
    
    results = []
    # Extract shapes (polygons) from the binary mask
    mask_shapes = shapes(mask_resized, mask=mask_resized, transform=transform)
    
    for geom, value in mask_shapes:
        results.append({'geometry': shape(geom), 'properties': {'class': 'deforested'}})
    
    return gpd.GeoDataFrame.from_features(results, crs=crs)

# --- 3. Main Execution ---
# Initialize model
model = build_unet()
# Load pre-trained weights here: model.load_weights('forest_model.h5')

print("🛰️ Analyzing Satellite Imagery...")
# In a real scenario, you would compare two images (2023 vs 2024)
gdf_2024 = analyze_region("amazon_sector_2024.tif", model)

# Export to GeoJSON
output_file = "deforestation_report.geojson"
gdf_2024.to_file(output_file, driver='GeoJSON')

print(f"✅ Geospatial report generated: {output_file}")
print(f"🌳 Detected {len(gdf_2024)} areas of concern.")