"""
QGIS Processing script: "Ask in plain English (AI Land Cover)"

Type a request such as
    find roads, trees and water, ignore swimming pools, fast
and the tool works out the settings, runs the classification and loads the styled results.

Add it in QGIS: Processing Toolbox > Python icon > Add Script to Toolbox... > pick this file.
"""
import importlib.util
import os
import subprocess
import sys

from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingParameterFile,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString,
)

PROJECT_DIR = r"C:\Users\HP\Documents\qgis-ai-landcover"


def _helpers(project_dir):
    """Re-use the helpers (clean environment, style loader) from landcover_processing.py."""
    path = os.path.join(project_dir, "qgis", "landcover_processing.py")
    spec = importlib.util.spec_from_file_location("landcover_processing_helpers", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class AILandCoverAsk(QgsProcessingAlgorithm):
    REQUEST = "REQUEST"
    INPUT = "INPUT"
    PROJECT = "PROJECT"

    def name(self):
        return "ailandcoverask"

    def displayName(self):
        return "Ask in plain English"

    def group(self):
        return "AI Land Cover"

    def groupId(self):
        return "ailandcover"

    def shortHelpString(self):
        return ("Write what you want in normal words. Examples:\n"
                "- find roads, trees and water\n"
                "- how much forest is there? 0.5 m per pixel\n"
                "- map buildings and grass, ignore swimming pools, fast\n"
                "- detect \"solar panel\" and roads, more sensitive\n\n"
                "The image is the layer you choose below, unless your sentence names a file "
                "(e.g. 'in satellite.png on my desktop'). Words like fast/quick use the quick "
                "colour method; otherwise the AI method is used (slow on a laptop without GPU).")

    def createInstance(self):
        return AILandCoverAsk()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterString(
            self.REQUEST, "What should I do? (plain English)", multiLine=True,
            defaultValue="find roads, water and trees, fast"))
        self.addParameter(QgsProcessingParameterRasterLayer(
            self.INPUT, "Image (used if your sentence doesn't name one)", optional=True))
        p = QgsProcessingParameterFile(self.PROJECT, "Project folder (contains ask.py)",
                                       behavior=QgsProcessingParameterFile.Folder, defaultValue=PROJECT_DIR)
        p.setFlags(p.flags() | p.FlagAdvanced)
        self.addParameter(p)

    def processAlgorithm(self, parameters, context, feedback):
        project = self.parameterAsString(parameters, self.PROJECT, context) or PROJECT_DIR
        lp = _helpers(project)
        request = self.parameterAsString(parameters, self.REQUEST, context).strip()
        if not request:
            raise QgsProcessingException("Please type what you want to do.")
        layer = self.parameterAsRasterLayer(parameters, self.INPUT, context)
        python = lp._python_from_config(project)
        cmd = [python, "-u", "-W", "ignore", os.path.join(project, "ask.py"), "--no-qgis"]
        if layer is not None:
            cmd += ["--image", layer.source().split("|")[0]]
        cmd.append(request)
        feedback.pushInfo(f"Your request: {request}\n")

        flags = 0x08000000 if sys.platform == "win32" else 0
        proc = subprocess.Popen(cmd, cwd=project, env=lp._clean_env(), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace", creationflags=flags)
        tif = gpkg = None
        for line in proc.stdout:
            line = line.rstrip()
            if feedback.isCanceled():
                proc.kill()
                raise QgsProcessingException("Cancelled.")
            if line.startswith("PROGRESS "):
                try:
                    feedback.setProgress(float(line.split()[1]))
                except ValueError:
                    pass
            elif line.startswith("RESULT_TIF "):
                tif = line[len("RESULT_TIF "):].strip()
            elif line.startswith("RESULT_GPKG "):
                gpkg = line[len("RESULT_GPKG "):].strip()
            elif line:
                feedback.pushInfo(line)
        code = proc.wait()
        if code != 0 or not tif or not gpkg:
            raise QgsProcessingException("The request could not be completed - see the log above.")

        base = os.path.basename(tif).replace("_classified.tif", "")
        for uri, name, qml in ((gpkg + "|layername=landcover", f"{base} land cover polygons", gpkg[:-5] + ".qml"),
                               (tif, f"{base} classified", tif[:-4] + ".qml")):
            details = QgsProcessingContext.LayerDetails(name, context.project(), name)
            details.setPostProcessor(lp._ApplyStyle.make(qml))
            context.addLayerToLoadOnCompletion(uri, details)
        return {"OUTPUT_FOLDER": os.path.dirname(tif)}
