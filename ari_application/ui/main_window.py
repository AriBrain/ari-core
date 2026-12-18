# **Standard Library Imports**
import sys
import os
import pickle

# **Third-Party Library Imports**
import pyqtgraph as pg
from dotenv import load_dotenv

# **PyQt Imports**
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QWidget, QHBoxLayout, QGridLayout, QSpacerItem, QSizePolicy, QListWidgetItem
)

# **Project-Specific Imports (Ordered by Functionality)**
from ari_application.controllers.mouse_interactions import MouseInteractions
from ari_application.models.nifti_loader import NiftiLoader
from ari_application.models.metrics import Metrics
from ari_application.models.image_processing import ImageProcessing
from ari_application.orth_views.orth_view_setup import OrthViewSetup
from ari_application.orth_views.orth_view_update import OrthViewUpdate
from ari_application.analyses.ARI import pyARI
from ari_application.resources.styles import Styles

from ari_application.ui.components.left_side_bar import LeftSideBar, StatImageItem
from ari_application.ui.components.tabs.tblARI import TblARI
from ari_application.ui.components.tabs.tblROI import TblROI
from ari_application.ui.components.ui_helpers import UIHelpers
from ari_application.ui.components.upload_files import UploadFiles
from ari_application.ui.components.three_d_viewer import ThreeDViewer
from ari_application.ui.components.tabs.whole_brain_thresholding import WBTing
from ari_application.ui.components.tabs.initiate_tabs import InitiateTabs
from ari_application.ui.components.cluster_work_station import ClusterWorkStation
from ari_application.ui.components.message_box import MessageLogger
from ari_application.ui.components.orth_viewer_controls import OrthViewerControls
from ari_application.ui.components.save_and_export import SaveAndExportTab, PROJECT_FILE_FORMAT_VERSION
from ari_application.ui.components.menu_bar import MenuBar
from ari_application.ui.welcome_overlay import WelcomeOverlay


# Load enviornmental variables
load_dotenv()

class BrainNav(QMainWindow):
    def __init__(self):
        super().__init__()
        print(f"PYDEVD_WARN_EVALUATION_TIMEOUT = {os.getenv('PYDEVD_WARN_EVALUATION_TIMEOUT')}")
        # BrainNav.__init__()  [Main Application Initialization]
        #
        # The window is built empty. Data arrives afterwards through the
        # welcome overlay: start_new_analysis() for a statistic map, or
        # open_project_file() for a saved .ari project.
        #
        # ├── Empty session state (_reset_session_state)
        # ├── Initializes Core Components
        # │   ├── self.orth_view_setup (OrthViewSetup)
        # │   ├── self.mouse_interactions (MouseInteractions)
        # │   ├── self.orth_view_update (OrthViewUpdate)
        # │   ├── self.metrics (Metrics)
        # │   ├── self.nifti_loader (NiftiLoader)
        # │   ├── self.upload_files (UploadFiles)
        # │   ├── self.image_processing (ImageProcessing)
        # │   ├── self.ARI (pyARI)
        # │
        # ├── Sets Default Parameters (alpha, threshold, etc.)
        # ├── Sets Window Properties (Title, Screen Size)
        # │
        # ├── Creates Main Layout
        # │   ├── self.central_widget (QWidget)  [Root Widget]
        # │   ├── self.main_layout (QHBoxLayout)  [Main Horizontal Layout]
        # │
        # ├── Initializes UI Components
        # │   ├── self.init_panes()  [Creates left_container & right_container]
        # │   │   ├── Calls `init_panes()`
        # │   │   │   ├── Creates slice_layout (QGridLayout) [2×2 grid for slices]
        # │   │   │   ├── Creates left_container (QWidget)
        # │   │   │   ├── Creates right_container (QWidget)
        # │   │   │   └── Creates `outer_layout` (QHBoxLayout) and sets as central widget
        # │   │
        # │   ├── self.init_sidebar()  [Creates Sidebar (Stat Images, Templates, Atlas)]
        # │   ├── self.init_menu()  [Creates Menu Bar]
        # │
        # └── Creates the welcome overlay (shown by main() once the window is up)

        # Set by start_new_analysis (or restored by open_project_file)
        self.start_input = None
        self.main_window = self  # Store reference to the main window

        # set root directory
        self.root_dir = os.path.dirname(__file__)

        # === Default Parameters === #
        self.default_alpha = 60  
        self.alpha = 0.6         
        self.default_threshold = 75
        self.threshold = 75

        # === Default Input Settings === #
        # These maybe be changed by the user in teh settings menu bar
        self.input = {
            'simes': 'Simes',
            'conn': 18,
            'alpha': 0.05,
            'twosidedTest': True,
            'tdf': None,  # set from the start input when data is loaded
        }

        # Initialize orientation labels for orthviews
        self.orientation_labels = {
            'axial': [],
            'sagittal': [],
            'coronal': []
        }

        # MessageLogger must exist before any subsystem that might log during
        # construction (NiftiLoader.load_bg / load_overlay can fail and call
        # message_box.error). Its widget is built later by init_message_box();
        # pre-init writes are buffered and flushed then.
        self.message_box        = MessageLogger(self)

        self.nifti_loader       = NiftiLoader(self)

        # Empty session: no statistic map, template or results yet.
        self._reset_session_state()

        # True while start_new_analysis loads the first map. NiftiLoader.load_bg
        # checks it so it doesn't set up the orth views before ARI has run.
        self.defer_viewer_setup = False

        # === Initialize Core Functionalities === #
        self.orth_view_setup    = OrthViewSetup(self)
        self.mouse_interactions = MouseInteractions(self)
        self.orth_view_update   = OrthViewUpdate(self)
        self.metrics            = Metrics(self)
        self.upload_files       = UploadFiles(self)
        self.image_processing   = ImageProcessing(self)
        self.ARI                = pyARI(self)

        # === Initialize UI Components === #
        self.tblARI             = TblARI(self)
        self.tblROI             = TblROI(self)
        self.UIHelp             = UIHelpers(self)
        self.threeDviewer       = ThreeDViewer(self)
        self.WBTing             = WBTing(self)
        self.save_export        = SaveAndExportTab(self)
        self.initiate_tabs      = InitiateTabs(self)
        self.cluster_ws         = ClusterWorkStation(self)
        self.left_side_bar      = LeftSideBar(self)
        self.orth_view_controls = OrthViewerControls(self)
        self.menu_bar           = MenuBar(self)

        # === Set Window Properties === #
        self.setWindowTitle("ARIBrain")
        # Maximization happens at the show site (main() calls
        # showMaximized()) — the platform-guaranteed route on macOS. Setting
        # the window state or geometry here pre-show proved unreliable:
        # setGeometry sizes the CLIENT area (title bar added on top pushed
        # the bottom panes off-screen), and a pre-show
        # setWindowState(WindowMaximized) can be ignored by the platform
        # plugin.

        # === Central Widget & Layout === #
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)            

        # Connect signals from the left side bar to the upload_files methods
        self.left_side_bar.stat_image_add_clicked.connect(self.upload_files.upload_stat_image)
        self.left_side_bar.template_add_clicked.connect(self.upload_files.upload_template_dialog)
        self.left_side_bar.atlas_add_clicked.connect(self.upload_files.upload_atlas_dialog)
        self.left_side_bar.mask_add_clicked.connect(self.upload_files.upload_mask_dialog)

        self.init_panes()       # Creates left_container & right_container contained in outer_layout 
        # self.menu_bar.init_menu()        # Creates menu bar

        self.main_layout = QHBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(10)

        # Ensure Central Widget Uses Main Layout
        self.central_widget.setLayout(self.main_layout)

        # For tracking mouse movement
        self._dragging = False  # Flag to track if the mouse is being dragged
        self._last_pos = None  # Variable to store the last mouse position

        self._right_dragging = False
        self._right_last_pos = None

        self._mouse_pressed = False  # Flag to differentiate single click and dra

        self.cluster_tab_blink_timer = QTimer(self)
        self.cluster_tab_blink_timer.timeout.connect(self.tblARI.blink_cluster_tab_title)

        self.cluster_tab_blink_state = False  # Track state of the cluster tab title

        # Dimmed layer with the welcome card (new analysis, open project,
        # demo data). main() opens it once the window is shown.
        self.welcome = WelcomeOverlay(self)

    # ------------------------------------------------------------------
    # Session state and loading data
    # ------------------------------------------------------------------

    def _reset_session_state(self):
        """
        Put every per-session attribute back to its empty state.

        Runs once in __init__, and again at the start of start_new_analysis
        (which also clears the views of a session it replaces) so a failed
        attempt leaves nothing behind for the retry.
        """
        self.fileInfo = {}
        self.atlasInfo = {}
        # User-uploaded atlas (Phase 1 of docs/ATLAS_TDP_PLAN.md). Keyed
        # the same way as atlasInfo: int file_nr_template for built-in
        # templates, ('data_as_template', file_nr) for the statmap-as-
        # template case. Empty until UploadFiles.upload_atlas_dialog
        # runs the loader.
        self.userAtlasInfo = {}
        # The canonical-reoriented atlas image itself, kept so a statmap
        # uploaded later can be given its own analysis grid without the
        # user re-uploading the atlas. Session-only; never pickled.
        self.userAtlasImage = None
        # Analysis masks uploaded this session (UploadFiles.upload_mask_dialog).
        # Which mask each statmap uses lives on fileInfo[file_nr]['mask_source'].
        self.userMasks = []
        self.file_nr = 0
        self.file_nr_template = 0
        self.templates = {}
        self.statmap_templates = {}
        self.aligned_statMapInfo = {(self.file_nr, self.file_nr_template): {}}
        self.aligned_templateInfo = {(self.file_nr, self.file_nr_template): {}}

        # === UI Parameters === #
        self.ui_params = {
            'selected_row': [],
            'selected_cluster_id': [],
            'gradmap': True,
            '3d_brain_data' : None,
            '3d_brain_pause': False,
            # Drives OrthViewUpdate.update_slices: 'cluster' renders the
            # ARI cluster overlay (default), 'atlas' renders the
            # user-uploaded atlas for visual verification, 'roi' will be
            # used post-analysis to highlight a selected ROI.
            'overlay_mode': 'cluster',
            'selected_roi_label': None,
            # Categorical (fixed HSV palette) vs heatmap (viridis of TDP).
            # Heatmap only available after compute_roi_tdps has built
            # fileInfo[file_nr]['roi_tdp_lut'] for the active statmap.
            'atlas_colour_mode': 'categorical',
        }

        # Item widgets of the sidebar's statistical images list
        self.stat_image_items = []

        # Initialize 3D crosshair position
        self.sagittal_slice = 0  # Initialize the sagittal slice index
        self.coronal_slice  = 0  # Initialize the coronal slice index
        self.axial_slice    = 0  # Initialize the axial slice index

        # Set by NiftiLoader.load_bg. Code checks hasattr(self,
        # 'data_bg_index') to tell whether a background is loaded yet.
        if hasattr(self, 'data_bg_index'):
            del self.data_bg_index

    def has_session(self):
        """True once a statistic map and background are loaded."""
        return hasattr(self, 'data_bg_index')

    def _clear_session_views(self):
        """
        Empty the widgets that show results of the previous session, before
        a new analysis replaces it. open_project_file refills them instead.
        """
        self.left_side_bar.stat_images_list.clear()
        self.tblARI.clear_table()
        self.cluster_ws.work_station_table.clearContents()
        self.cluster_tab_blink_timer.stop()
        # ROI tab and the sidebar's atlas list follow the (now empty) atlas
        self.tblROI.restore_from_session()
        self.left_side_bar.refresh_atlas_list()

    def start_new_analysis(self, start_input):
        """
        Load the statistic map and background chosen in the welcome overlay,
        fill the sidebar and run ARI.

        start_input holds the choices: data_dir, map_type, file_type, tdf,
        template_dir, template_mask_fp and show_template.

        A session already loaded is replaced; the welcome overlay asks the
        user first. Returns False when the map or the background could not
        be loaded: the loaders log the reason to the message log, and the
        session is left empty (also when one was replaced) so the user can
        try again.
        """
        replacing = self.has_session()
        self._reset_session_state()
        if replacing:
            self._clear_session_views()
        self.start_input = start_input
        self.input['tdf'] = start_input['tdf']

        # The crosshairs exist by now, so load_bg would set up the orth
        # views straight away. On a first load that has to wait until ARI
        # has run: runARI ends with setup_viewer().
        self.defer_viewer_setup = True
        try:
            self.nifti_loader.load_overlay(start_input['data_dir'])
            bg_loaded = self.nifti_loader.load_bg(start_input['template_dir'])
        finally:
            self.defer_viewer_setup = False

        if self.file_nr not in self.fileInfo or not bg_loaded:
            self._reset_session_state()
            self.menu_bar.update_actions()
            return False

        # The sidebar was built while the session was still empty
        sidebar = self.left_side_bar
        sidebar.add_statmap_to_list(start_input['data_dir'])
        sidebar.template_list.clear()
        for file_info in self.templates.values():
            sidebar.template_list.addItem(file_info['filename'])
        sidebar.template_list.setCurrentRow(self.file_nr_template)
        sidebar.refresh_atlas_list()
        sidebar.refresh_mask_list()

        self.metrics.show_metrics()
        self.ARI.runARI()
        self.menu_bar.update_actions()
        return True

    # Keys open_project_file needs; the rest are optional (older .ari files)
    _PROJECT_KEYS = (
        'fileInfo', 'atlasInfo', 'file_nr', 'file_nr_template',
        'data_bg_index', 'aligned_statMapInfo', 'aligned_templateInfo',
        'ui_params', 'templates', 'statmap_templates', 'ranges',
        'start_input',
    )

    def open_project_file(self, file_name):
        """
        Restore a saved .ari project into this window, replacing whatever
        session it holds. Used by the welcome overlay and by Load Project
        on the Save & Export tab.

        Returns False, with the reason in the message log, when the file
        can't be read or isn't a complete ARIbrain project. In that case
        nothing in the current session has been changed.
        """
        try:
            with open(file_name, "rb") as file:
                project_data = pickle.load(file)
        except Exception as e:
            self.message_box.error(
                f"Could not read project {os.path.basename(file_name)}: {e}",
                exc_info=True,
            )
            return False

        missing = [k for k in self._PROJECT_KEYS
                   if not isinstance(project_data, dict) or k not in project_data]
        if missing:
            self.message_box.error(
                f"{os.path.basename(file_name)} is not a complete ARIbrain "
                f"project (missing: {', '.join(missing)})."
            )
            return False

        saved_version = project_data.get('version')
        if saved_version is None:
            self.message_box.warn(
                f"Project file has no version tag (expected {PROJECT_FILE_FORMAT_VERSION}); "
                "some fields may load with defaults."
            )
        elif saved_version != PROJECT_FILE_FORMAT_VERSION:
            self.message_box.warn(
                f"Project file format version {saved_version} differs from current "
                f"{PROJECT_FILE_FORMAT_VERSION}; some fields may not restore cleanly."
            )

        # === Session state === #
        self.start_input            = project_data['start_input']
        self.input['tdf']           = self.start_input.get('tdf')
        self.fileInfo               = project_data['fileInfo']
        self.atlasInfo              = project_data['atlasInfo']
        self.file_nr                = project_data['file_nr']
        self.file_nr_template       = project_data['file_nr_template']
        self.data_bg_index          = project_data['data_bg_index']
        self.templates              = project_data['templates']
        self.statmap_templates      = project_data['statmap_templates']
        self.aligned_statMapInfo    = project_data['aligned_statMapInfo']
        self.aligned_templateInfo   = project_data['aligned_templateInfo']
        self.ranges                 = project_data['ranges']
        self.ui_params              = project_data['ui_params']
        # Backfill keys that older .ari saves don't include, so the
        # overlay-mode branching in OrthViewUpdate.update_slices and the
        # 3D viewer don't KeyError on legacy projects.
        self.ui_params.setdefault('overlay_mode', 'cluster')
        self.ui_params.setdefault('selected_roi_label', None)
        self.ui_params.setdefault('atlas_colour_mode', 'categorical')
        self.ui_params.setdefault('3d_brain_pause', False)
        # Rebuilt by restore_user_atlas_state below
        self.userAtlasInfo          = {}
        self.userAtlasImage         = None
        # Session list only; the masks the loaded statmaps were analysed with
        # are recovered from their fileInfo['mask_source'] by the sidebar.
        self.userMasks              = []

        self.sagittal_dim = 0
        self.coronal_dim  = 1
        self.axial_dim    = 2
        tmpdata             = self.templates[self.file_nr_template]['data']
        self.sagittal_slice = tmpdata.shape[self.sagittal_dim] // 2
        self.coronal_slice  = tmpdata.shape[self.coronal_dim] // 2
        self.axial_slice    = tmpdata.shape[self.axial_dim] // 2

        # === Sidebar === #
        sidebar = self.left_side_bar
        self.stat_image_items.clear()
        sidebar.stat_images_list.clear()
        for name in project_data.get('stat_image_names', []):
            item_widget = StatImageItem(name)
            item = QListWidgetItem(sidebar.stat_images_list)
            item.setSizeHint(item_widget.sizeHint())
            sidebar.stat_images_list.setItemWidget(item, item_widget)
            self.stat_image_items.append(item_widget)

        sidebar.template_list.clear()
        for name in project_data.get('template_names', []):
            sidebar.template_list.addItem(name)
        sidebar.template_list.setCurrentRow(self.file_nr_template)
        sidebar.refresh_mask_list()

        # === Views === #
        # The cluster table and cluster image only exist once a threshold has
        # been applied; a project saved straight after the ARI run has neither
        # and shows like a fresh run (setup_viewer below).
        active = self.fileInfo[self.file_nr]
        if active.get('tblARI_df') is not None:
            self.tblARI.update_table(active['tblARI_df'])
        else:
            self.tblARI.clear_table()
        if 'img_clus' in active:
            self.metrics.update_overlay_image(self.file_nr, cluster_label=None)
        self.metrics.show_metrics()
        self.orth_view_setup.setup_viewer()
        # Re-align the user atlas from its saved path (aligned volumes
        # aren't pickled — kept out to keep .ari files small) and sync
        # the ROI tab UI. Also clears stale atlas state when the loaded
        # project has none.
        self.save_export.restore_user_atlas_state(project_data.get('user_atlas'))

        self.message_box.info(
            f"Project loaded: {os.path.basename(file_name)} "
            f"({len(self.fileInfo)} statmaps, {len(self.templates)} templates, "
            f"{len(self.atlasInfo)} atlas entries)"
        )
        self.menu_bar.update_actions()
        return True


    def init_panes(self):
        # outer_layout (QHBoxLayout)  [Main layout]
        # ├── left_container (QWidget)  [Contains slices]
        # │   └── slice_layout (QGridLayout)  [2×2 grid for slices and metrics]
        # │       ├── sag_layout (QVBoxLayout)  [Sagittal slice]
        # │       │   ├── orth_title_style('Sagittal Slice') (QLabel)
        # │       │   └── sagittal_view (pg.ImageView)
        # │       │
        # │       ├── cor_layout (QVBoxLayout)  [Coronal slice]
        # │       │   ├── orth_title_style('Coronal Slice') (QLabel)
        # │       │   └── coronal_view (pg.ImageView)
        # │       │
        # │       ├── ax_layout (QVBoxLayout)  [Axial slice]
        # │       │   ├── orth_title_style('Axial Slice') (QLabel)
        # │       │   └── axial_view (pg.ImageView)
        # │       │
        # │       ├── metrics_layout (QVBoxLayout)  [Metrics and controls]
        # │       │   ├── orth_title_style('Metrics') (QLabel)
        # │       │   ├── metrics_container_layout (QVBoxLayout)
        # │       │   │   ├── metrics_label (QLabel)  [Displays data metrics]
        # │       │   │   ├── sliders_group_box (QGroupBox)  ["Controls"]
        # │       │   │   │   └── sliders_layout (QVBoxLayout)
        # │       │   │   │       ├── transparency_control_layout (QVBoxLayout)
        # │       │   │   │       │   ├── overlay_transparency_label (QLabel)  ["Overlay Transparency"]
        # │       │   │   │       │   ├── slider_reset_layout (QHBoxLayout)
        # │       │   │   │       │   │   ├── alpha_slider (QSlider)  [Range: 0-100, Default: self.default_alpha]
        # │       │   │   │       │   │   └── reset_button (QPushButton)  ["Reset View"]
        # │       │   │   │       │
        # │       │   │   │       └── transparency_control_layout added to sliders_layout
        # │       │   │   ├── sliders_group_box added to metrics_container_layout
        # │       │   ├── metrics_container_layout added to metrics_layout
        # │
        # ├── right_container (QWidget)  [Contains table and cluster controls]
        # │   └── right_layout (QVBoxLayout)
        # │       ├── table_widget (QTableWidget)  [Displays cluster data]
        # │       ├── work_station_container (QWidget)  [Cluster work station]
        # │       └── container_widget (QWidget)  [Cluster controls]
        # │
        # └── outer_layout set as central widget
        
        # Create the grid layout for the slices
        self.slice_layout = QGridLayout()
        self.slice_layout.setSpacing(5)
        # Keep the outer margins tight — every vertical pixel counts against
        # the two fixed-height 435px tile rows fitting on laptop screens.
        self.slice_layout.setContentsMargins(5, 5, 5, 5)

        # Create the three ImageViews
        self.axial_view = pg.ImageView()
        self.sagittal_view = pg.ImageView()
        self.coronal_view = pg.ImageView()

        # self.axial_view.getView().invertY(True)
        # self.sagittal_view.getView().invertY(True)
        # self.coronal_view.getView().invertY(True)


        for view in [self.axial_view, self.sagittal_view, self.coronal_view]:
            view.ui.histogram.hide()
            view.ui.roiBtn.hide()
            view.ui.menuBtn.hide()
            # Scale with the window instead of a hard 400x400: fixed panes
            # overflowed their grid cells on smaller screens (titles painting
            # over neighbouring panes) and wasted space on larger ones.
            # pg.ImageView letterboxes its content (ViewBox aspect is locked),
            # so a non-square pane still shows an undistorted brain.
            view.setMinimumSize(300, 300)
            view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            view.setStyleSheet(" ".join(Styles.orth_view_styling))

        # ---------------------------
        #  Create each "tile" layout
        # ---------------------------

        # Each tile: fixed-height title + expanding view, tight spacing. The
        # view absorbs whatever height the grid row provides, so titles always
        # sit flush on their own pane regardless of window size.

        # 1) Sagittal tile
        sag_layout = QVBoxLayout()
        sag_layout.setSpacing(2)
        sag_layout.setContentsMargins(0, 0, 0, 0)
        sag_layout.addWidget(Styles.orth_title_style('Sagittal Slice', 400, 35))
        sag_layout.addWidget(self.sagittal_view)

        # 2) Coronal tile
        cor_layout = QVBoxLayout()
        cor_layout.setSpacing(2)
        cor_layout.setContentsMargins(0, 0, 0, 0)
        cor_layout.addWidget(Styles.orth_title_style('Coronal Slice', 400, 35))
        cor_layout.addWidget(self.coronal_view)

        # 3) Axial tile
        ax_layout = QVBoxLayout()
        ax_layout.setSpacing(2)
        ax_layout.setContentsMargins(0, 0, 0, 0)
        ax_layout.addWidget(Styles.orth_title_style('Axial Slice', 400, 35))
        ax_layout.addWidget(self.axial_view)

        # 4) “Metrics” tile (title + metrics label + slider + reset button)
        cluster_viewer_layout = QVBoxLayout()
        cluster_viewer_layout.setSpacing(2)
        cluster_viewer_layout.setContentsMargins(0, 0, 0, 0)
        # metrics_layout.addWidget(Styles.orth_title_style('Metrics', 400, 35))
        cluster_viewer_layout.addWidget(Styles.cluster_viewer_title_style('3D Cluster Viewer', 400, 35))

        # -- A container for the metrics label + the sliders group
        self.cluster_viewer_container = QVBoxLayout()

        self.threeDviewer.init_3d_cluster_viewer()

        cluster_viewer_layout.addLayout(self.cluster_viewer_container)

        # -------------------------------------
        #  Place all four tiles into a 2×2 grid
        # -------------------------------------
        self.slice_layout.addLayout(sag_layout, 0, 0)
        self.slice_layout.addLayout(cor_layout, 0, 1)

        # **Add Vertical Spacer**
        # Fixed small gap (was Expanding): with two fixed-height 435px tile
        # rows, an expanding spacer competed for vertical budget on laptop
        # screens and contributed to the bottom-row titles overlapping the
        # upper panes. A fixed 10px keeps the visual separation without
        # claiming space the tiles need.
        vertical_spacer = QSpacerItem(20, 10, QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.slice_layout.addItem(vertical_spacer, 1, 0, 1, 2)  # Row 1, spanning both columns

        self.slice_layout.addLayout(ax_layout, 2, 0)
        self.slice_layout.addLayout(cluster_viewer_layout, 2, 1)

        # Let the two pane rows and both columns share the window's space
        # equally; the spacer row and controls row keep their natural height.
        self.slice_layout.setRowStretch(0, 1)
        self.slice_layout.setRowStretch(2, 1)
        self.slice_layout.setColumnStretch(0, 1)
        self.slice_layout.setColumnStretch(1, 1)

        # -------------------------------------
        #  Create a button panel to control some aspects of the viewers.
        # -------------------------------------

        # Initiate the viewer controls, this will generate viewer_control_container
        # Then we can add it to the slice layout
        self.viewer_control_container = self.orth_view_controls.init_viewer_controls()

        # Add the container to the slice layout
        self.slice_layout.addWidget(self.viewer_control_container, 3, 0, 1, 2)  # Span two columns

        # Initialize other panels and get their container widgets
        self.table_container = self.initiate_tabs.init_table()           # Table widget
        self.initiate_tabs.thresholding_dropdown_clicked.connect(self.WBTing.update_threshold_option)


        self.work_station_container = self.cluster_ws.init_work_station()    # Work station container widget and slider groupset
        self.message_log_container = self.message_box.init_message_box()     # Message box init
        # self.init_cluster_edit_buttons()  # Cluster controls container

        # -----------------------------
        # Left Column: Slices Layout
        # -----------------------------
        # (Assuming your slice_layout already has the four tiles.)
        self.left_container = QWidget()
        self.left_container.setLayout(self.slice_layout)

        # -----------------------------
        # Right Column: Additional Elements (vertical stack)
        # -----------------------------
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)
        right_layout.setAlignment(Qt.AlignTop)
        right_layout.addWidget(self.table_container, alignment=Qt.AlignTop)
        right_layout.addWidget(self.work_station_container, alignment=Qt.AlignTop)
        right_layout.addWidget(self.message_log_container, alignment=Qt.AlignTop)

        self.right_container = QWidget()
        self.right_container.setLayout(right_layout)

        # -----------------------------
        # Outer Layout: Place Left and Right Columns Side by Side
        # -----------------------------
        outer_layout = QHBoxLayout()
        outer_layout.setContentsMargins(10, 10, 10, 10)
        outer_layout.setSpacing(10)

        # **First add sidebar (self.left_panel_container)**
        outer_layout.addWidget(self.left_side_bar.left_panel_container, alignment=Qt.AlignLeft)

        # **Then add the main panes (self.left_container)**
        # No alignment flag here: AlignTop would cap the pane grid at its
        # size hint and block the views from expanding with the window.
        # Stretch 3:2 between panes and the right column.
        outer_layout.addWidget(self.left_container, stretch=3)

        # **Finally, add right panel**
        outer_layout.addWidget(self.right_container, stretch=2, alignment=Qt.AlignTop)

        # Set the outer layout as the central widget's layout
        self.central_widget.setLayout(outer_layout)


        # Install the MouseInteractions event filter for each view.
        # This ensures that the eventFilter method in the MouseInteractions class will handle mouse events for these views.
        # The eventFilter method processes various mouse interactions like clicks, drags, zooms, and scrolls.
        # By passing self.mouse_interactions, we are connecting the MouseInteractions instance created earlier in BrainNav
        # to handle events from the corresponding views' scenes.
        self.axial_view.getView().scene().installEventFilter(self.mouse_interactions)
        self.sagittal_view.getView().scene().installEventFilter(self.mouse_interactions)
        self.coronal_view.getView().scene().installEventFilter(self.mouse_interactions)

        # Connect mouse click events to a function
        self.axial_view.getView().scene().sigMouseClicked.connect(lambda evt: self.mouse_interactions.on_mouse_click(evt, 'axial'))
        self.sagittal_view.getView().scene().sigMouseClicked.connect(lambda evt: self.mouse_interactions.on_mouse_click(evt, 'sagittal'))
        self.coronal_view.getView().scene().sigMouseClicked.connect(lambda evt: self.mouse_interactions.on_mouse_click(evt, 'coronal'))

        # Crosshairs
        self.crosshair_pen = pg.mkPen('r', width=2)
        self.axial_crosshair_h = pg.InfiniteLine(angle=0, pen=self.crosshair_pen)
        self.axial_crosshair_v = pg.InfiniteLine(angle=90, pen=self.crosshair_pen)
        self.sagittal_crosshair_h = pg.InfiniteLine(angle=0, pen=self.crosshair_pen)
        self.sagittal_crosshair_v = pg.InfiniteLine(angle=90, pen=self.crosshair_pen)
        self.coronal_crosshair_h = pg.InfiniteLine(angle=0, pen=self.crosshair_pen)
        self.coronal_crosshair_v = pg.InfiniteLine(angle=90, pen=self.crosshair_pen)

        self.axial_view.addItem(self.axial_crosshair_h)
        self.axial_view.addItem(self.axial_crosshair_v)
        self.sagittal_view.addItem(self.sagittal_crosshair_h)
        self.sagittal_view.addItem(self.sagittal_crosshair_v)
        self.coronal_view.addItem(self.coronal_crosshair_h)
        self.coronal_view.addItem(self.coronal_crosshair_v)



if __name__ == '__main__':
    app = QApplication(sys.argv)
    viewer = BrainNav()
    viewer.show()
    sys.exit(app.exec_())
