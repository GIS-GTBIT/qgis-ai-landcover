"""Write QGIS style files (.qml) so the outputs open already coloured."""
from __future__ import annotations

from xml.sax.saxutils import escape

from .settings import ClassInfo


def raster_qml(classes: list[ClassInfo]) -> str:
    entries = "\n".join(
        f'        <paletteEntry value="{c.id}" color="{c.color}" alpha="255" label="{escape(c.name)}"/>'
        for c in classes)
    return f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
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
{entries}
      </colorPalette>
    </rasterrenderer>
    <brightnesscontrast brightness="0" contrast="0"/>
    <huesaturation saturation="0" colorizeOn="0" grayscaleMode="0"/>
    <rasterresampler maxOversampling="2"/>
  </pipe>
  <blendMode>0</blendMode>
</qgis>
"""


def _rgba(hex_color: str, a: int = 255) -> str:
    h = hex_color.lstrip("#")
    return f"{int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a}"


def vector_qml(classes: list[ClassInfo]) -> str:
    cats = "\n".join(
        f'      <category render="true" symbol="{i}" value="{escape(c.name)}" label="{escape(c.name)}"/>'
        for i, c in enumerate(classes))
    syms = "\n".join(f"""      <symbol type="fill" name="{i}" alpha="0.75" clip_to_extent="1" force_rhr="0">
        <layer class="SimpleFill" enabled="1" pass="0" locked="0">
          <Option type="Map">
            <Option type="QString" name="color" value="{_rgba(c.color)}"/>
            <Option type="QString" name="outline_color" value="{_rgba(c.color)}"/>
            <Option type="QString" name="outline_style" value="solid"/>
            <Option type="QString" name="outline_width" value="0.2"/>
            <Option type="QString" name="outline_width_unit" value="MM"/>
            <Option type="QString" name="style" value="solid"/>
          </Option>
        </layer>
      </symbol>""" for i, c in enumerate(classes))
    return f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.28" styleCategories="AllStyleCategories">
  <renderer-v2 type="categorizedSymbol" attr="class_name" enableorderby="0" symbollevels="0" forceraster="0">
    <categories>
{cats}
    </categories>
    <symbols>
{syms}
    </symbols>
  </renderer-v2>
  <blendMode>0</blendMode>
  <featureBlendMode>0</featureBlendMode>
  <layerOpacity>1</layerOpacity>
</qgis>
"""


def write_styles(classes: list[ClassInfo], raster_qml_path: str, vector_qml_path: str) -> None:
    with open(raster_qml_path, "w", encoding="utf-8") as f:
        f.write(raster_qml(classes))
    with open(vector_qml_path, "w", encoding="utf-8") as f:
        f.write(vector_qml(classes))
