from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices, QKeySequence
from PyQt5.QtWidgets import (
    QAction, QComboBox, QDialog, QFormLayout, QLineEdit, QMessageBox, QPushButton,
)

from ari_application import app_version

KNOWLEDGE_BASE_URL = 'https://aribrain.eu/index.php?page=docs'
ISSUES_URL = 'https://github.com/AriBrain/ari-core/issues'


class MenuBar:
    def __init__(self, brain_nav):
        self.brain_nav = brain_nav
        # Actions that need a loaded session; see update_actions()
        self.session_actions = []
        self.init_menu()

    def init_menu(self):
        bn = self.brain_nav
        menubar = bn.menuBar()

        file_menu = menubar.addMenu('File')
        self._add(file_menu, 'New analysis…', self.new_analysis, QKeySequence.New)
        self._add(file_menu, 'Open project…', self.open_project, QKeySequence.Open)
        self._add(file_menu, 'Save project…', bn.save_export.save_project,
                  QKeySequence.Save, needs_session=True)
        file_menu.addSeparator()
        # The same dialogs as the + buttons in the sidebar
        self._add(file_menu, 'Add statistical map…',
                  bn.upload_files.upload_stat_image, needs_session=True)
        self._add(file_menu, 'Add template…',
                  bn.upload_files.upload_template_dialog, needs_session=True)
        self._add(file_menu, 'Add atlas…',
                  bn.upload_files.upload_atlas_dialog, needs_session=True)
        self._add(file_menu, 'Add analysis mask…',
                  bn.upload_files.upload_mask_dialog, needs_session=True)
        file_menu.addSeparator()
        self._add(file_menu, 'Analysis settings…', self.open_analysis_settings)
        file_menu.addSeparator()
        quit_action = self._add(file_menu, 'Quit', bn.close, QKeySequence.Quit)
        quit_action.setMenuRole(QAction.QuitRole)  # macOS: in the app menu

        help_menu = menubar.addMenu('Help')
        self._add(help_menu, 'Knowledge base',
                  lambda: QDesktopServices.openUrl(QUrl(KNOWLEDGE_BASE_URL)))
        self._add(help_menu, 'Report an issue',
                  lambda: QDesktopServices.openUrl(QUrl(ISSUES_URL)))
        about_action = self._add(help_menu, 'About ARIbrain', self.show_about)
        about_action.setMenuRole(QAction.AboutRole)  # macOS: in the app menu

        self.update_actions()

    def _add(self, menu, text, slot, shortcut=None, needs_session=False):
        action = QAction(text, self.brain_nav)
        if shortcut is not None:
            action.setShortcut(shortcut)
        # Drop the triggered(checked) argument: some slots take optional args
        action.triggered.connect(lambda checked=False: slot())
        menu.addAction(action)
        if needs_session:
            self.session_actions.append(action)
        return action

    def update_actions(self):
        """Enable the actions that need data only once a session is loaded."""
        loaded = self.brain_nav.has_session()
        for action in self.session_actions:
            action.setEnabled(loaded)

    def new_analysis(self):
        self.brain_nav.welcome.show_new_analysis()

    def open_project(self):
        self.brain_nav.welcome.open_project()

    def show_about(self):
        version = app_version()
        QMessageBox.about(
            self.brain_nav, 'About ARIbrain',
            f"<h3>ARIbrain{f' {version}' if version else ''}</h3>"
            "<p>All-Resolutions Inference for fMRI statistical maps.</p>"
            f"<p><a href='{KNOWLEDGE_BASE_URL}'>Knowledge base</a> · "
            f"<a href='{ISSUES_URL}'>Report an issue</a></p>")


    def open_analysis_settings(self):       
        """
        Opens a settings dialog for configuring analysis parameters, allowing the user to adjust key options.
        
        This dialog provides the following adjustable settings:
        - **Significance Level (alpha):** A numeric input field to specify the alpha level for statistical significance.
        - **Connectivity Criterion:** A dropdown to select the connectivity criterion, with options of 6, 18, or 26.
        - **Local Test:** A dropdown to choose between 'Simes' and 'Robust variant of Simes' for local testing.
        - **Statistical Test:** A dropdown to select the type of test, with options for 'Two-sided test' or 'One-sided test'.
        
        After making selections, the user can:
        - Click "OK" to save the settings, which calls `save_analysis_settings`.
        - Click "Cancel" to close the dialog without saving changes.
        
        This function initiates the dialog window and manages the display and interactivity of the settings options.
        """

        dialog = QDialog(self.brain_nav)
        dialog.setWindowTitle('Analysis Settings')

        # Create a form layout for the settings
        layout = QFormLayout(dialog)

        # Significance Level input (alpha)
        self.alpha_edit = QLineEdit(str(self.brain_nav.input['alpha']))
        layout.addRow('Significance level:', self.alpha_edit)

        # Connectivity criterion dropdown
        self.conn_combo = QComboBox()
        self.conn_combo.addItems(['6', '18', '26'])
        self.conn_combo.setCurrentText(str(self.brain_nav.input['conn']))
        layout.addRow('Connectivity criterion:', self.conn_combo)

        # Local test dropdown
        self.local_test_combo = QComboBox()
        self.local_test_combo.addItems(['Simes', 'Robust variant of Simes'])
        self.local_test_combo.setCurrentText(self.brain_nav.input['simes'])
        layout.addRow('Local test:', self.local_test_combo)

        # Statistical test dropdown
        self.statistical_test_combo = QComboBox()
        self.statistical_test_combo.addItems(['Two-sided test', 'One-sided test'])

        # Set the current selection based on the existing input
        if self.brain_nav.input.get('twosidedTest', False):
            self.statistical_test_combo.setCurrentText('Two-sided test')
        elif self.brain_nav.input.get('onesidedTest', False):
            self.statistical_test_combo.setCurrentText('One-sided test')

        layout.addRow('Statistical test:', self.statistical_test_combo)

        # Add OK and Cancel buttons
        ok_button = QPushButton('OK')
        ok_button.clicked.connect(lambda: self.save_analysis_settings(dialog))
        layout.addWidget(ok_button)

        cancel_button = QPushButton('Cancel')
        cancel_button.clicked.connect(dialog.reject)
        layout.addWidget(cancel_button)

        dialog.setLayout(layout)
        dialog.exec_()

    
    def save_analysis_settings(self, dialog):
        """
        Saves the analysis settings input by the user and updates the configuration dictionary accordingly.
        
        This method collects user-provided settings from the `open_analysis_settings` dialog and stores them 
        in `self.input` with the following details:
        
        - **Significance Level (alpha):** Parses the user-entered text for alpha level and converts it to a float.
        - **Connectivity Criterion:** Sets the connectivity criterion as an integer based on the selected dropdown option.
        - **Local Test:** Stores the selected local test type (either 'Simes' or 'Robust variant of Simes').
        - **Statistical Test Flags:** Updates `twosidedTest` and `onesidedTest` flags in `self.input` based on the user's selection.

        The degrees of freedom of a t-map are not set here: they come with the
        map (welcome form or project file).

        Once all settings are stored, the dialog is accepted to close.
        """

        # Save the user input to the self.input dictionary
        self.brain_nav.input['alpha'] = float(self.alpha_edit.text())
        self.brain_nav.input['conn'] = int(self.conn_combo.currentText())
        self.brain_nav.input['simes'] = self.local_test_combo.currentText()

        # Reset the test type flags
        self.brain_nav.input['twosidedTest'] = False
        self.brain_nav.input['onesidedTest'] = False

        # Update based on the selected test
        selected_test = self.statistical_test_combo.currentText()
        if selected_test == 'Two-sided test':
            self.brain_nav.input['twosidedTest'] = True
        elif selected_test == 'One-sided test':
            self.brain_nav.input['onesidedTest'] = True

        # Close the dialog
        dialog.accept()
