"""
QGIS Processing script: "AI Land Cover Classification"

Add it in QGIS:  Processing Toolbox > (Python icon) > Add Script to Toolbox... > pick this file.
It then appears under  Scripts > AI Land Cover > AI Land Cover Classification.

This script does NOT run the AI inside QGIS. It starts classify.py with the separate
Python environment that has PyTorch/LangSAM installed (see _python_exe below),
shows its messages in the log, and loads the styled results into the map.
"""
import os
import re
import subprocess
import sys

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString,
    QgsProcessingOutputRasterLayer,
    QgsProcessingOutputVectorLayer,
    QgsSettings,
)

# QGIS copies this script into its own scripts folder, so the script can't know where the
# project is. You choose the Project folder once in the form; QGIS remembers it here.
SETTINGS_KEY = "ai_landcover/project_folder"
NO_PROJECT = ("Project folder is missing or wrong. In the form, set 'Project folder' to the "
              "qgis-ai-landcover folder (the one that contains classify.py). "
              "You only need to do this once - QGIS remembers it.")


def _is_project(folder):
    return bool(folder) and os.path.isfile(os.path.join(folder, "classify.py"))


def _saved_project():
    """The remembered project folder, or "" if none was chosen yet (or it was moved)."""
    saved = QgsSettings().value(SETTINGS_KEY, "", type=str)
    if _is_project(saved):
        return saved
    here = os.path.dirname(os.path.dirname(os.path.abspath(globals().get("__file__", ""))))
    return here if _is_project(here) else ""     # script opened directly from the project


def _remember_project(folder):
    folder = os.path.normpath(folder)
    QgsSettings().setValue(SETTINGS_KEY, folder)
    return folder


def _python_exe(project_dir):
    """Find the AI Python, in the same order as _paths.bat: python_exe in config.yaml (if filled in),
    then the folder written in local_path.txt, then the project folder.
    (Simple text search, because QGIS's Python may not have a YAML library.)"""
    cfg = os.path.join(project_dir, "config.yaml")
    if os.path.exists(cfg):
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                m = re.match(r'\s*python_exe\s*:\s*["\']?([^"\'#]+?)["\']?\s*(#.*)?$', line)
                if m and m.group(1).strip():
                    return m.group(1).strip()
    root = project_dir
    local = os.path.join(project_dir, "local_path.txt")
    if os.path.isfile(local):
        with open(local, encoding="utf-8-sig", errors="replace") as f:
            lines = [line.replace('"', "").strip() for line in f]
        root = next((line for line in lines if line), project_dir)
    return os.path.join(root, "venv", "Scripts", "python.exe")


def _check_python(python):
    if not os.path.isfile(python):
        raise QgsProcessingException(
            f"AI Python not found: {python}\nRun setup_env.bat in the project folder, or write the folder "
            "of your AI install in local_path.txt (see README.md).")


def _clean_env():
    """QGIS sets its own Python / GDAL / PROJ / Qt variables. They confuse the separate AI Python
    (e.g. PYTHONEXECUTABLE makes it forget its own libraries), so remove them."""
    drop_prefixes = ("PYTHON", "GDAL", "PROJ", "QGIS", "QT_", "O4W", "OSGEO4W", "GISBASE", "VIRTUAL_ENV")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(drop_prefixes)}
    qgis_prefix = os.path.normcase(os.path.dirname(os.path.dirname(sys.executable)))
    paths = [p for p in env.get("PATH", "").split(os.pathsep)
             if p and not os.path.normcase(p).startswith(qgis_prefix) and "qgis" not in p.lower()]
    env["PATH"] = os.pathsep.join(paths)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


class _ApplyStyle(QgsProcessingLayerPostProcessorInterface):
    """Applies a .qml style to a layer after QGIS has loaded it."""
    _keep = []  # QGIS needs these objects to stay alive

    def __init__(self, qml):
        super().__init__()
        self.qml = qml

    def postProcessLayer(self, layer, context, feedback):
        if layer and os.path.exists(self.qml):
            layer.loadNamedStyle(self.qml)
            layer.triggerRepaint()

    @classmethod
    def make(cls, qml):
        p = cls(qml)
        cls._keep.append(p)
        return p


class AILandCoverClassification(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    PROMPT = "PROMPT"
    PIXEL_SIZE = "PIXEL_SIZE"
    OUTPUT_FOLDER = "OUTPUT_FOLDER"
    PROJECT = "PROJECT"
    OUT_RASTER = "OUT_RASTER"
    OUT_VECTOR = "OUT_VECTOR"

    def name(self):
        return "ailandcoverclassification"

    def displayName(self):
        return "AI Land Cover Classification"

    def group(self):
        return "AI Land Cover"

    def groupId(self):
        return "ailandcover"

    def shortHelpString(self):
        return ("Classifies an RGB satellite/drone image into the land-cover classes you type "
                "(e.g. 'road, waterbody, forest').\n\n"
                "It uses AI: LangSAM (GroundingDINO + Segment Anything) finds each class from its name. "
                "This takes several minutes on a computer without an NVIDIA GPU.\n\n"
                "Outputs: classified GeoTIFF (0 = unclassified, 1.. = classes in prompt order), "
                "polygon GeoPackage with class_name and area, preview PNG and area CSV.\n\n"
                "Edit config.yaml in the project folder to change colours, AI thresholds and minimum areas.")

    def createInstance(self):
        return AILandCoverClassification()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(self.INPUT, "Input image (JPG / PNG / TIF)"))
        self.addParameter(QgsProcessingParameterString(
            self.PROMPT, "Classes to find (comma separated)", defaultValue="road, waterbody, forest"))
        self.addParameter(QgsProcessingParameterNumber(
            self.PIXEL_SIZE, "Pixel size in metres (only for images WITHOUT georeference; 0 = unknown)",
            type=QgsProcessingParameterNumber.Double, defaultValue=0.0, minValue=0.0, optional=True))
        project = _saved_project()
        self.addParameter(QgsProcessingParameterFolderDestination(
            self.OUTPUT_FOLDER, "Output folder (default: project outputs\\<image name>)",
            defaultValue=os.path.join(project, "outputs") if project else None))
        self.addParameter(QgsProcessingParameterFile(
            self.PROJECT, "Project folder - the folder that contains classify.py (choose once, then remembered)",
            behavior=QgsProcessingParameterFile.Folder, defaultValue=project or None))
        self.addOutput(QgsProcessingOutputRasterLayer(self.OUT_RASTER, "Classified raster"))
        self.addOutput(QgsProcessingOutputVectorLayer(self.OUT_VECTOR, "Land-cover polygons"))

    def checkParameterValues(self, parameters, context):
        if not _is_project(self.parameterAsString(parameters, self.PROJECT, context)):
            return False, NO_PROJECT
        return super().checkParameterValues(parameters, context)

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsRasterLayer(parameters, self.INPUT, context)
        if layer is None:
            raise QgsProcessingException("Please choose an input image.")
        image = layer.source().split("|")[0]
        prompt = self.parameterAsString(parameters, self.PROMPT, context).strip()
        pixel_size = self.parameterAsDouble(parameters, self.PIXEL_SIZE, context)
        project = self.parameterAsString(parameters, self.PROJECT, context)
        if not _is_project(project):
            raise QgsProcessingException(NO_PROJECT)
        project = _remember_project(project)
        # Output folder left empty (QGIS calls that a "temporary" output) -> the project's outputs folder
        if parameters.get(self.OUTPUT_FOLDER) in (None, "", QgsProcessing.TEMPORARY_OUTPUT):
            out_dir = os.path.join(project, "outputs")
        else:
            out_dir = self.parameterAsString(parameters, self.OUTPUT_FOLDER, context)
        # Saving into the main "outputs" folder -> use a sub-folder named after the image
        if os.path.normcase(os.path.abspath(out_dir)) == os.path.normcase(os.path.join(project, "outputs")):
            out_dir = os.path.join(out_dir, os.path.basename(image).split(".")[0])
        script = os.path.join(project, "classify.py")
        python = _python_exe(project)
        _check_python(python)
        os.makedirs(out_dir, exist_ok=True)

        cmd = [python, "-u", "-W", "ignore", script, image, "--prompt", prompt,
               "--method", "ai", "--out", out_dir]
        if pixel_size and pixel_size > 0:
            cmd += ["--pixel-size", str(pixel_size)]
        feedback.pushInfo("Running: " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
        feedback.pushInfo("This can take several minutes on a computer without an NVIDIA GPU...")

        env = _clean_env()
        env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        proc = subprocess.Popen(cmd, cwd=project, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                creationflags=flags)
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
            raise QgsProcessingException(f"classify.py failed (exit code {code}). See the log above.")

        tif = os.path.abspath(os.path.join(project, tif)) if not os.path.isabs(tif) else tif
        gpkg = os.path.abspath(os.path.join(project, gpkg)) if not os.path.isabs(gpkg) else gpkg
        vec_uri = gpkg + "|layername=landcover"
        base = os.path.basename(tif).replace("_classified.tif", "")

        for uri, name, qml in ((vec_uri, f"{base} land cover polygons", os.path.splitext(gpkg)[0] + ".qml"),
                               (tif, f"{base} classified", os.path.splitext(tif)[0] + ".qml")):
            details = QgsProcessingContext.LayerDetails(name, context.project(), name)
            details.setPostProcessor(_ApplyStyle.make(qml))
            context.addLayerToLoadOnCompletion(uri, details)

        preview = tif.replace("_classified.tif", "_preview.png")
        feedback.pushInfo(f"\nPreview picture: {preview}")
        feedback.pushInfo(f"Area table: {tif.replace('_classified.tif', '_areas.csv')}")
        return {self.OUT_RASTER: tif, self.OUT_VECTOR: vec_uri, self.OUTPUT_FOLDER: out_dir}
