<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.28" styleCategories="AllStyleCategories">
  <pipe>
    <rasterrenderer type="paletted" band="1" opacity="1" alphaBand="-1" nodataColor="">
      <rasterTransparency>
        <singleValuePixelList>
          <pixelListEntry min="0" max="0" percentTransparent="100"/>
        </singleValuePixelList>
      </rasterTransparency>
      <colorPalette>
        <paletteEntry value="0" color="#000000" alpha="0" label="unclassified"/>
        <paletteEntry value="1" color="#7f7f7f" alpha="255" label="road"/>
        <paletteEntry value="2" color="#1f6fe5" alpha="255" label="waterbody"/>
        <paletteEntry value="3" color="#0b5d1e" alpha="255" label="forest"/>
        <paletteEntry value="4" color="#d9534f" alpha="255" label="building"/>
        <paletteEntry value="5" color="#9be15d" alpha="255" label="grass"/>
        <paletteEntry value="6" color="#c8a165" alpha="255" label="bare soil"/>
      </colorPalette>
    </rasterrenderer>
    <brightnesscontrast brightness="0" contrast="0"/>
    <huesaturation saturation="0" colorizeOn="0" grayscaleMode="0"/>
    <rasterresampler maxOversampling="2"/>
  </pipe>
  <blendMode>0</blendMode>
</qgis>
