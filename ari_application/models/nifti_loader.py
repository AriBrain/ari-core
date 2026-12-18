import nibabel as nib
import numpy as np
# from scipy.ndimage import zoom
# from nilearn import image, plotting
# from nilearn.image import resample_to_img
from nilearn.masking import compute_epi_mask
from PyQt5.QtWidgets import QInputDialog, QMessageBox
from PyQt5.QtWidgets import QInputDialog, QMessageBox
import pyqtgraph as pg
import os
from ari_application import get_package_dir

from ari_application.orth_views.orth_view_setup import OrthViewSetup
from ari_application.models.image_processing import ImageProcessing
from ari_application.models.image_processing import ImageProcessing


# Where a statmap's analysis mask came from, stored as fileInfo['mask_source'].
#   {'kind': 'auto'}                                  non-NaN and non-zero (R rule)
#   {'kind': 'user', 'full_path': ..., 'filename': ...} an uploaded mask file
#   {'kind': 'legacy'}                                 non-NaN only; projects saved
#                                                      before the mask fix have no
#                                                      mask_source and used this
AUTO_MASK_SOURCE = {'kind': 'auto'}
LEGACY_MASK_SOURCE = {'kind': 'legacy'}

# The fileInfo keys a statmap has straight after loading — check_file_type's
# output plus the atlas analysis grid, which is mask-independent. Everything
# else on fileInfo[file_nr] was computed with a particular analysis mask
# (p-values, cluster tree, gradient map, thresholding and ROI results, the
# cached Hommel object), so changing the mask resets the statmap to these.
_STATMAP_LOADER_KEYS = frozenset({
    'type', 'df', 'valid', 'selected', 'filename', 'full_path', 'header',
    'data', 'mask', 'grad_map', 'newAffine', 'original_orientation',
    'original_data_dimensions', 'affine', 'sform', 'mask_source',
    'atlas_on_analysis_grid', 'last_thresholding_method',
})


class NiftiLoader:
    def __init__(self, BrainNaV):

        # Initialize the Metrics with a reference to the BrainNav instance.
        # :param brain_nav: Instance of the BrainNav class.
        self.brain_nav = BrainNaV

    def load_bg(self, file_path):
        file_nr = self.brain_nav.file_nr
        # file_nr_template = self.brain_nav.file_nr_template
        
        # Retrieve the template directory 
        templates = self.brain_nav.templates

        # Set the dimensions for the data
        self.brain_nav.sagittal_dim = 0
        self.brain_nav.coronal_dim  = 1
        self.brain_nav.axial_dim    = 2

        try:
            # We always take all the .nii template files in the template_dir plus the uploaded data for backgrounds
            for file_nr_template, filename in enumerate(f for f in os.listdir(self.brain_nav.start_input['template_dir']) if f.endswith('.nii')):
                
                # Create the template dictionary if it doesnt exist. 
                if file_nr_template not in templates:
                    templates[file_nr_template] = {'image': None, 'data': None, 'original_bg_affine': None, 'filename': None, 'full_path': None,
                                                   'statMap': False}

                # Load the template image
                image_path  = os.path.join(self.brain_nav.start_input['template_dir'], filename)
                image       = nib.load(image_path)
                image       = nib.as_closest_canonical(image)
                data_out    = np.ascontiguousarray(image.get_fdata())

                # Set the loaded image and metadata in the BrainNav `templates` dictionary for later use
                templates[file_nr_template].update({
                    'filename': filename,  # Store just the filename (e.g. 'T1_template.nii.gz')
                    'full_path': os.path.join(self.brain_nav.start_input['template_dir'], filename),  # Full path for future access
                    'image': image,  # Store the NIfTI image object
                    'data': data_out,  # Store the image data as a NumPy array
                    'original_bg_affine': image.affine  # Keep the original affine matrix for correct spatial referencing
                })

                # Initate the data for the orth and 3d viewer based on inital seletion on start window.
                if filename == self.brain_nav.start_input['show_template']:
                    # Set the current template image and data
                    tmpdata = data_out
                    which_template = file_nr_template

                # load and align the atlas to the current template image
                self.load_atlases(image, file_nr_template)
                # self.brain_nav.atlasInfo[(file_nr, file_nr_template)] = self.load_atlases(image)
            
            # add one to the the file_nr_template to accommodate the uploaded data 
            file_nr_template += 1

            # Add the uploaded data to the list of templates
            fp =  self.brain_nav.start_input['data_dir']
            image = nib.load(fp)  # Load the NIfTI file
            image = nib.as_closest_canonical(image)
            data_out =  np.ascontiguousarray(image.get_fdata())

            # Orientation mismatches between statmap and template are the most
            # common cause of "the brain looks sideways" tickets — surface the
            # loaded shape and axcodes so the user can sanity-check at a glance.
            self.brain_nav.message_box.info(
                f"Loaded statmap: {os.path.basename(fp)}, shape={data_out.shape}, "
                f"orientation={''.join(nib.aff2axcodes(image.affine))}"
            )

            # Initialize and set the statMap image and metadata in the BrainNav `templates` dictionary
            templates[file_nr_template] = {
                'filename': os.path.basename(fp),       # Just the file name (e.g., 'activation_map.nii.gz')
                'image': image,                         # The loaded NIfTI image object
                'data': data_out,                       # Image data as a NumPy array
                'original_bg_affine': image.affine,     # Original affine matrix for spatial reference
                'statMap': True                         # Flag this entry as a statMap overlay
            }

            # Initate the data for the orth and 3d viewer based on inital seletion on start window.
            # If user selected raw data as initial background we set it here.
            if self.brain_nav.start_input['show_template'] == 'raw_data':
                # Set the current template image and data
                tmpdata = data_out
                which_template = file_nr_template

            self.brain_nav.data_bg_index = file_nr_template
            self.brain_nav.statmap_templates[file_nr] = templates[file_nr_template]

            # load and align the atlas to the current template image
            # self.load_atlases(image, file_nr_template)
            self.load_atlases(image, ('data_as_template', file_nr))


            # Update the file_nr_template to match the selected intial template
            file_nr_template = which_template
            self.brain_nav.file_nr_template = file_nr_template

            # Here we load the template mask that goes with the MNI template T1 in the template dir. 
            # We use this later on to mask out the skull and other non-brain areas for the 3d viewer
            # Here we make sure that the template mask is in the same orientation as the template image.
            image_3d_viewer = nib.load(self.brain_nav.start_input['template_mask_fp'])
            image_3d_viewer             = nib.as_closest_canonical(image_3d_viewer)
            data_3d_viewer              = image_3d_viewer.get_fdata().T
            data_3d_viewer              = np.ascontiguousarray(data_3d_viewer)
            transposed_image_3d_viewer  = nib.Nifti1Image(data_3d_viewer, affine=image_3d_viewer.affine, header=image_3d_viewer.header)
            data_out_3d_viewer, _, _    = ImageProcessing.rotate_volume(transposed_image_3d_viewer, image_type = 'background')
            self.brain_nav.ui_params['3d_brain_data'] = data_out_3d_viewer


            if self.brain_nav.start_input['show_template'] == 'user_template':
                # here we will load the user defined template (selected on startup) and add it to the list as constructed above
                # this will need some work as we need to do quality and alignment test etc. 
                pass


            # define center slices for orthoview
            
            self.brain_nav.sagittal_slice   = tmpdata.shape[ self.brain_nav.sagittal_dim ] // 2
            self.brain_nav.coronal_slice    = tmpdata.shape[ self.brain_nav.coronal_dim ] // 2 
            self.brain_nav.axial_slice      = tmpdata.shape[ self.brain_nav.axial_dim ] // 2 

        
            # Display metrics and set up the viewer
            # Metrics.show_metrics(self.brain_nav)
            if hasattr(self, 'metrics'):
                self.metrics.show_metrics()
            # On the first load (BrainNav.start_new_analysis) ARI hasn't run
            # yet, so there is nothing aligned to show: skip, and let the
            # setup_viewer() call at the end of runARI do the work. When
            # load_bg is called later, e.g. from
            # UploadFiles.upload_template_dialog, the call runs as intended.
            if (hasattr(self.brain_nav, 'axial_crosshair_h')
                    and not getattr(self.brain_nav, 'defer_viewer_setup', False)):
                OrthViewSetup(self.brain_nav).setup_viewer()

            return True

        except Exception as e:
            self.brain_nav.message_box.error(
                f"Failed to load background template: {e}", exc_info=True
            )
            return False
        
    def load_data_as_bg(self, file_path):
        """
        Loads data as a background template with a composite key (file_nr, template_index).
        This allows associating templates with specific files for easy reference.
        
        Args:
            file_path (str): Path to the NIfTI file to load as background.
        
        Returns:
            tuple: The composite key (file_nr, template_index) for the loaded template
        """
        tmp_templates = {}

        # Get current file_nr 
        file_nr = self.brain_nav.file_nr
        statmap_index = self.brain_nav.data_bg_index
        
        # # Create a template index for this file
        # # Check if any templates exist for this file already
        # template_indices = [key[1] for key in self.brain_nav.templates.keys() 
        #                 if isinstance(key, tuple) and key[0] == file_snr]
        
        # template_index = max(template_indices) if template_indices else 0
        
        # Create composite key
        # composite_key = (statmap_index, file_nr)
        key = statmap_index
        
        try:
            # Load the image
            image = nib.load(file_path)
            image = nib.as_closest_canonical(image)
            data_out = np.ascontiguousarray(image.get_fdata())

            # swap the data template to the new one (we made a back up on load_bg to reinstate later)
            # templates[key] = {'image': None, 'data': None, 'original_bg_affine': None}      
            # Swap in the new data template (we made a backup earlier in load_bg to reinstate later)
            tmp_templates = {
                'filename': os.path.basename(file_path),
                'full_path': file_path,
                'image': image,
                'data': data_out,
                'original_bg_affine': image.affine
            }


            # Save template for swapping when user selects other statmap
            self.brain_nav.statmap_templates[file_nr] = tmp_templates

            # Load and align the atlas to the current template image this will swap the statmap template in atlasInfo
            # self.load_atlases(image, key)
            
            # Store atlas aligned to data-as-template with a special key
            self.load_atlases(image, ('data_as_template', file_nr))
            
        except Exception as e:
            self.brain_nav.message_box.error(
                f"Failed to load data as background: {e}", exc_info=True
            )
            return None
        
    # Under construction!
    def add_template(self, file_path):
        file_nr_template = self.brain_nav.file_nr_template


        image = nib.load(file_path)  # Load the NIfTI file
        image = nib.as_closest_canonical(image)
        data_out =  np.ascontiguousarray(image.get_fdata())

        # match the atlast
        self.load_atlases(image, file_nr_template)


        # Set the (new) image and data in the BrainNav instance for later use
        self.brain_nav.templates[file_nr_template]['image'] = image
        self.brain_nav.templates[file_nr_template]['data'] = data_out
        self.brain_nav.templates[file_nr_template]['original_bg_affine'] = image.affine    

    @staticmethod
    def parse_atlas_codebook(codebook_path):
        """
        Parse an AAL2-style codebook text file. Each line has the shape
        `<row_id> <name_token(s)> <int_label>` (at least three whitespace-
        separated columns). Returns {int_label: title_cased_name}.

        Logic is byte-for-byte the same as the previous inline parser inside
        load_atlases — preserved verbatim so the AAL2 codebook still parses
        identically after this refactor. Callers that need a fallback on
        malformed files should wrap in try/except.
        """
        codebook = {}
        with open(codebook_path, 'r') as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 3:
                    code = int(parts[2])  # e.g., 2001
                    name = ' '.join(parts[1:-1]) if len(parts) > 3 else parts[1]
                    name = name.replace('_', ' ').title()
                    codebook[code] = name
        return codebook

    def load_user_atlas(self, file_path):
        """
        Load a user-supplied atlas NIfTI (integer-labelled ROI map) and align
        it to every loaded template — and to every statmap-as-template entry
        — so it survives template switches without re-aligning.

        Mirrors load_atlases (which is hardcoded to AAL2) but:
          - Takes the path from the UI instead of from disk-bundled assets.
          - Auto-generates a codebook from the unique non-zero labels when no
            AAL2-style sidecar .txt is found next to the file.
          - Builds a stable RGBA LUT sized to max(label)+1 so np.take(lut,
            atlas_slice, axis=0) renders directly through the existing overlay
            pipeline.
          - Stores under self.brain_nav.userAtlasInfo (keyed the same way as
            atlasInfo) so it lives alongside AAL2 without colliding.

        On failure, logs to the in-app message box and returns False so the
        caller can decide whether to flip UI state. Returns True on success.
        """
        try:
            atlas_img = nib.load(file_path)
        except Exception as e:
            self.brain_nav.message_box.log_message(
                f"<span style='color: red;'>Failed to load atlas: {e}</span>"
            )
            return False

        # Capture the atlas's spatial reference frame before canonical
        # reorientation. Atlas-based TDP only makes sense when the atlas and
        # the background data share a standard (MNI/Talairach) space, because
        # align_images is a header-based resample — it reconciles grids but
        # can't bring native-space data into MNI (that needs registration,
        # which this app doesn't do).
        atlas_space_code, atlas_space_label = self._spatial_space(atlas_img)
        if atlas_space_code < 3:
            self.brain_nav.message_box.log_message(
                f"<span style='color: orange;'>Uploaded atlas reports a "
                f"'{atlas_space_label}' spatial frame, not a standard "
                f"(MNI/Talairach) space. If the atlas isn't in MNI space, its "
                f"alignment to the data will be unreliable.</span>"
            )

        atlas_img = nib.as_closest_canonical(atlas_img)
        atlas_data = atlas_img.get_fdata()

        if atlas_data.ndim != 3:
            self.brain_nav.message_box.log_message(
                f"<span style='color: red;'>Atlas must be 3D, got shape "
                f"{atlas_data.shape}.</span>"
            )
            return False

        unique_labels = np.unique(atlas_data[atlas_data > 0])
        if unique_labels.size == 0:
            self.brain_nav.message_box.log_message(
                "<span style='color: red;'>Atlas has no non-zero voxels — "
                "nothing to label.</span>"
            )
            return False

        # Round to nearest int before casting, in case the NIfTI is float32
        # (AAL2 is — labels arrive as 2001.0, etc.).
        unique_labels = np.round(unique_labels).astype(int)
        labels_set = set(unique_labels.tolist())

        # Codebook: sidecar .txt in AAL2 format if present, else auto-generate.
        codebook = self._load_atlas_codebook(file_path, labels_set)

        # Stable LUT sized to max(label)+1. Most rows stay transparent; only
        # ROI rows get an HSV-cycled colour. Alpha is set to brain_nav.alpha
        # so it matches the cluster overlay's transparency.
        lut = self._build_atlas_lut(unique_labels)

        # Align against every template + every statmap-as-template entry.
        # alignment uses order=0 (nearest-neighbour) to preserve integer
        # labels — the same call load_atlases makes for AAL2.
        n_template_alignments = 0
        for template_key, template_entry in self.brain_nav.templates.items():
            template_image = template_entry.get('image')
            if template_image is None:
                continue
            aligned = self._align_atlas_to_template(atlas_img, template_image)
            self.brain_nav.userAtlasInfo[template_key] = {
                'filename': os.path.basename(file_path),
                'full_path': file_path,
                'data': aligned,
                'codebook': codebook,
                'lut': lut,
                'original_affine': atlas_img.affine,
            }
            n_template_alignments += 1

        # Raw-data backgrounds (statmap-as-template) are the case most at risk:
        # unlike the bundled MNI template, an uploaded statmap may be in native
        # space. Collect any that aren't in a standard frame and warn once.
        native_backgrounds = []
        for file_nr, stm in self.brain_nav.statmap_templates.items():
            template_image = stm.get('image')
            if template_image is None:
                continue
            code, _ = self._spatial_space(template_image)
            if code < 2:  # 0 unknown / 1 scanner = not normalized
                native_backgrounds.append(stm.get('filename', f'statmap {file_nr}'))
            aligned = self._align_atlas_to_template(atlas_img, template_image)
            self.brain_nav.userAtlasInfo[('data_as_template', file_nr)] = {
                'filename': os.path.basename(file_path),
                'full_path': file_path,
                'data': aligned,
                'codebook': codebook,
                'lut': lut,
                'original_affine': atlas_img.affine,
            }
            n_template_alignments += 1

        # Analysis-grid alignment. The two loops above prepare atlases for
        # display (one per background). ROI TDP itself should be computed on
        # the raw data grid — matching the cluster path's philosophy of "run
        # analysis on the statmap, coregister for display, not the other way
        # round." For each loaded statmap, resample the atlas onto its
        # canonical grid then transpose to match the analysis grid that
        # indexp_linear indexes into (Utilities.getPVals uses fileInfo['mask'].T
        # → indices into fileInfo['data'].T shape). _mask_positions_for_roi
        # then does a direct O(1) lookup instead of walking through the
        # template's aligned_index_data.
        self.brain_nav.userAtlasImage = atlas_img
        n_analysis_alignments = self.align_atlas_to_analysis_grids()

        self.brain_nav.message_box.log_message(
            f"<span style='color: lightgreen;'>Atlas loaded: "
            f"{os.path.basename(file_path)} — {len(unique_labels)} ROIs, "
            f"aligned to {n_template_alignments} background(s) for display "
            f"and {n_analysis_alignments} statmap(s) for TDP computation."
            f"</span>"
        )

        if native_backgrounds:
            names = ", ".join(native_backgrounds)
            self.brain_nav.message_box.log_message(
                f"<span style='color: orange;'>Warning: {names} appear(s) to be "
                f"in native/scanner space, not MNI. Atlas alignment onto raw "
                f"data assumes the data is spatially normalized — ROI overlays "
                f"and TDPs for that background may be misplaced.</span>"
            )

        return True

    def align_atlas_to_analysis_grids(self, file_nr=None):
        """
        Resample the loaded user atlas onto the analysis grid of one statmap
        (`file_nr`) or of every loaded statmap (`file_nr=None`), storing the
        result as fileInfo[...]['atlas_on_analysis_grid'].

        ROI TDP is computed on the raw data grid — matching the cluster path's
        philosophy of "run the analysis on the statmap, coregister for
        display, not the other way round". The `.T` matches the transpose in
        Utilities.getPVals, so a flat C-order index from indexp_linear lines
        up with atlas_grid.ravel(order='C') voxel for voxel.

        Called by load_user_atlas for every statmap present at upload, and by
        check_file_type for each statmap loaded afterwards — without the
        second call, uploading a statmap after an atlas left that map with no
        analysis grid and Run silently produced nothing.

        Returns the number of statmaps aligned.
        """
        atlas_img = getattr(self.brain_nav, 'userAtlasImage', None)
        if atlas_img is None:
            return 0

        if file_nr is None:
            targets = list(self.brain_nav.fileInfo.items())
        else:
            info = self.brain_nav.fileInfo.get(file_nr)
            targets = [(file_nr, info)] if info is not None else []

        n = 0
        for _fn, file_info in targets:
            data = file_info.get('data')
            affine = file_info.get('affine')
            if data is None or affine is None:
                continue
            statmap_ref = nib.Nifti1Image(
                data, affine=affine, header=file_info.get('header')
            )
            aligned_img, _ = ImageProcessing.align_images(
                statmap_ref, atlas_img, order=0
            )
            aligned_data = np.round(aligned_img.get_fdata()).astype(np.int32)
            file_info['atlas_on_analysis_grid'] = np.ascontiguousarray(
                aligned_data.T
            )
            n += 1
        return n

    # ------------------------------------------------------------------
    # Analysis mask
    # ------------------------------------------------------------------

    @staticmethod
    def auto_mask(data):
        """
        The default analysis mask: voxels that are neither NaN nor exactly
        zero — the R ARIbrain app's autoMask rule.
        """
        return ~np.isnan(data) & (data != 0)

    @staticmethod
    def mask_source_of(file_info):
        """
        The statmap's mask source, treating a missing entry as legacy: only
        projects saved before the mask fix lack one, and those were analysed
        with the non-NaN-only rule.
        """
        return file_info.get('mask_source', LEGACY_MASK_SOURCE)

    @staticmethod
    def describe_mask_source(source):
        kind = source.get('kind')
        if kind == 'auto':
            return "auto (non-NaN, non-zero voxels)"
        if kind == 'user':
            return f"user mask {source.get('filename', '')}"
        return "legacy (every non-NaN voxel)"

    def load_user_mask(self, file_path, file_nr):
        """
        Read a mask NIfTI and bring it onto statmap `file_nr`'s analysis grid.

        Mirrors the R app's upload checks (the file must load and be 3D) but
        resamples rather than rejecting a different grid: header-based,
        nearest-neighbour, the same way atlases are aligned. That covers the
        common case of a 2 mm MNI mask used with a 3 mm statmap. A resample
        is reported, since boundary voxels can land either side of it.

        Any finite non-zero value counts as inside (R: `mask != 0`), so both
        binary masks and intensity-masked brains work.

        Returns (bool array on the statmap grid, [notes]) on success, or
        (None, error message) on failure. Does not change the statmap.
        """
        name = os.path.basename(file_path)
        try:
            img = nib.load(file_path)
        except Exception as e:
            return None, f"Could not read mask {name}: {e}"

        # A single-volume 4D file is still a 3D mask.
        img = nib.funcs.squeeze_image(img)
        if len(img.shape) != 3:
            return None, (f"Mask {name} must be a 3D volume; it has shape "
                          f"{img.shape}.")
        img = nib.as_closest_canonical(img)

        info = self.brain_nav.fileInfo[file_nr]
        data, affine = info['data'], info['affine']

        notes = []
        if img.shape == data.shape and np.allclose(img.affine, affine, atol=1e-3):
            vol = np.asarray(img.get_fdata())
        else:
            ref = nib.Nifti1Image(data, affine=affine, header=info.get('header'))
            aligned, _ = ImageProcessing.align_images(ref, img, order=0)
            vol = aligned.get_fdata()
            notes.append(
                f"Mask {name} was resampled from {img.shape} onto the "
                f"statmap grid {data.shape} (nearest neighbour, header-based)."
            )

        mask = np.isfinite(vol) & (vol != 0)
        if not mask.any():
            return None, (f"Mask {name} has no voxels inside the statmap's "
                          f"field of view — is it in the same space?")
        return mask, notes

    def reset_statmap_results(self, file_nr):
        """
        Drop everything on fileInfo[file_nr] that was computed with the
        current analysis mask, leaving the statmap as it was just after
        loading. Called before re-analysing with a different mask; without it
        the old cluster table, ROI results and cached Hommel object would
        survive the re-run and describe a mask that is no longer in use.
        """
        info = self.brain_nav.fileInfo[file_nr]
        for key in [k for k in info if k not in _STATMAP_LOADER_KEYS]:
            del info[key]
        info['grad_map'] = None

    def apply_analysis_mask(self, file_nr, source, user_mask=None):
        """
        Set statmap `file_nr`'s analysis mask and clear its results, ready
        for pyARI.runARI.

        source: AUTO_MASK_SOURCE, or {'kind': 'user', 'full_path',
        'filename'} together with `user_mask` from load_user_mask. A user mask
        is combined with the data as the R app did,
        `(!is.na(data)) & (mask != 0)`: it is authoritative about which voxels
        are brain, so zero-valued voxels inside it are kept as hypotheses.

        Returns False, leaving the statmap untouched, if the result would be
        empty.
        """
        info = self.brain_nav.fileInfo[file_nr]
        data = info['data']

        if source.get('kind') == 'user':
            mask = ~np.isnan(data) & user_mask
        else:
            mask = self.auto_mask(data)

        if not mask.any():
            self.brain_nav.message_box.error(
                f"The {self.describe_mask_source(source)} leaves no voxels to "
                f"analyse in {info.get('filename', 'this statmap')}; the "
                f"current mask was kept."
            )
            return False

        self.reset_statmap_results(file_nr)
        info['mask'] = mask
        info['mask_source'] = dict(source)
        self.log_analysis_mask(file_nr)
        return True

    def log_analysis_mask(self, file_nr):
        """
        One line saying which mask a statmap is analysed with and what it
        contains. A poor mask otherwise hides inside a plausible-looking
        result, so this runs on every load and every mask change.

        Reports m and its share of the volume, plus the two ways a mask can
        disagree with the data: non-zero data voxels it leaves out, and
        zero-valued voxels it takes in. Warns when most of the data falls
        outside the mask, which usually means the two are in different spaces.
        """
        info = self.brain_nav.fileInfo[file_nr]
        data, mask = info['data'], info['mask']
        source = self.mask_source_of(info)

        m = int(mask.sum())
        line = (f"Analysis mask for {info.get('filename', f'statmap {file_nr}')}: "
                f"{self.describe_mask_source(source)} — m = {m:,} voxels "
                f"({100 * m / mask.size:.1f}% of the volume)")

        informative = np.isfinite(data) & (data != 0)
        n_informative = int(informative.sum())
        excluded = int((informative & ~mask).sum())
        zeros_in = int((mask & (data == 0)).sum())
        if excluded:
            line += (f"; leaves out {excluded:,} non-zero data voxels "
                     f"({100 * excluded / max(n_informative, 1):.1f}% of the data)")
        if zeros_in:
            line += f"; includes {zeros_in:,} zero-valued voxels"

        if n_informative and excluded / n_informative > 0.25:
            self.brain_nav.message_box.warn(
                line + ". Most of the data lies outside this mask — check "
                       "that the mask and statmap are in the same space."
            )
        else:
            self.brain_nav.message_box.info(line)

    @staticmethod
    def _spatial_space(img):
        """
        Return (code, label) for a NIfTI's spatial reference frame, preferring
        the sform and falling back to the qform. NIfTI codes:
        0 unknown, 1 scanner (native), 2 aligned, 3 Talairach, 4 MNI.
        Used to flag when atlas alignment is being asked to relate images that
        aren't in a shared standard space.
        """
        labels = {0: 'unknown', 1: 'scanner/native', 2: 'aligned',
                  3: 'Talairach', 4: 'MNI'}
        try:
            code = int(img.header['sform_code'])
            if code == 0:
                code = int(img.header['qform_code'])
        except Exception:
            code = 0
        return code, labels.get(code, f'code {code}')

    def _load_atlas_codebook(self, atlas_path, labels_set):
        """
        Look for a sidecar `<basename>.txt` in the AAL2 codebook format next
        to the atlas NIfTI; parse it via the shared parse_atlas_codebook
        helper if it exists, and fill in `ROI <n>` defaults for any labels
        missing from the codebook (or for all labels if there's no sidecar).

        The returned codebook is restricted to labels that actually occur in
        the uploaded volume. A sidecar routinely names more regions than a
        given atlas contains (drop the AAL2 codebook next to a 20-region
        subset and it names 120), and every consumer — the ROIs-loaded
        readout, the pre-run preview table, the progress bar's denominator —
        treats the codebook as the region list.

        Logs whether a sidecar was found and how many labels it named vs.
        how many fell through to auto-generated defaults, so the user isn't
        guessing whether their codebook file was picked up.
        """
        codebook = {}
        candidates = self._sidecar_path_candidates(atlas_path)
        sidecar = next((c for c in candidates if os.path.exists(c)), None)

        if sidecar is not None:
            try:
                parsed = NiftiLoader.parse_atlas_codebook(sidecar)
                # Keep only the regions this atlas actually contains.
                codebook = {
                    int(lbl): parsed[int(lbl)]
                    for lbl in labels_set if int(lbl) in parsed
                }
                matched = len(codebook)
                self.brain_nav.message_box.log_message(
                    f"Codebook sidecar found: {os.path.basename(sidecar)} "
                    f"— {matched} of {len(labels_set)} atlas labels named."
                )
            except Exception as e:
                self.brain_nav.message_box.log_message(
                    f"<span style='color: orange;'>Codebook sidecar exists "
                    f"but failed to parse ({e}); using auto-generated names."
                    f"</span>"
                )
                codebook = {}
        else:
            tried = ", ".join(os.path.basename(c) for c in candidates)
            self.brain_nav.message_box.log_message(
                f"<span style='color: #888;'>No codebook sidecar found "
                f"(tried: {tried}) — using auto-generated 'ROI &lt;label&gt;' "
                f"names. Use Upload Codebook to attach anatomical names."
                f"</span>"
            )

        # Fill any missing labels with a default ROI <n> name.
        for lbl in labels_set:
            codebook.setdefault(int(lbl), f"ROI {int(lbl)}")
        return codebook

    def load_user_codebook(self, codebook_path):
        """
        Replace the codebook on every userAtlasInfo entry with names parsed
        from `codebook_path` (AAL2-format `.txt`). Preserves the auto-
        generated `ROI <label>` fallback for any labels missing from the
        file so no ROI ever renders as blank, and drops names for labels the
        atlas doesn't contain so the region count stays truthful.

        Returns True on a successful parse (regardless of how many labels
        matched), False if the file couldn't be read or the atlas isn't
        loaded yet. Callers typically re-render TblROI in-place after True.
        """
        if not self.brain_nav.userAtlasInfo:
            self.brain_nav.message_box.log_message(
                "<span style='color: orange;'>No user atlas loaded — "
                "upload an atlas before its codebook.</span>"
            )
            return False

        try:
            parsed = NiftiLoader.parse_atlas_codebook(codebook_path)
        except Exception as e:
            self.brain_nav.message_box.log_message(
                f"<span style='color: red;'>Failed to parse codebook "
                f"{os.path.basename(codebook_path)}: {e}</span>"
            )
            return False

        # Every userAtlasInfo entry (one per template + one per data-as-
        # template) shares the same label set — grab labels from any entry
        # to fill defaults for unmatched labels.
        sample_entry = next(iter(self.brain_nav.userAtlasInfo.values()))
        sample_atlas = sample_entry['data']
        labels_present = np.unique(sample_atlas[sample_atlas > 0]).astype(int)

        # Restricted to the labels present in the atlas, for the same reason
        # the upload path restricts the sidecar: the codebook doubles as the
        # region list everywhere downstream.
        new_codebook = {
            int(lbl): parsed.get(int(lbl), f"ROI {int(lbl)}")
            for lbl in labels_present
        }

        # Every entry keyed under the current atlas gets the new dict.
        # Reference-shared is fine — the codebook is immutable in practice.
        for entry in self.brain_nav.userAtlasInfo.values():
            entry['codebook'] = new_codebook

        matched = sum(1 for lbl in labels_present if int(lbl) in parsed)
        self.brain_nav.message_box.log_message(
            f"Codebook replaced from {os.path.basename(codebook_path)} — "
            f"{matched} of {len(labels_present)} labels named."
        )
        return True

    @staticmethod
    def _sidecar_path_candidates(atlas_path):
        """
        Return the sidecar codebook filenames to try, in order of preference.

        Historically the bundled AAL2 pair uses the `_CodeBook.txt` suffix
        (`AAL2.nii` + `AAL2_CodeBook.txt`), which the plain `<basename>.txt`
        rule alone silently misses — the loader then falls through to
        auto-generated `ROI <label>` names. Trying a small set of common
        conventions catches both bundled and user-created pairs. Order is
        preference: the exact-basename match wins over suffixed variants
        when both happen to exist.

        Also handles `.nii.gz`: `os.path.splitext` only strips the `.gz` on
        the first call, so we peel `.nii.gz` explicitly.
        """
        base = atlas_path
        if base.endswith('.nii.gz'):
            base = base[:-len('.nii.gz')]
        elif base.endswith('.nii'):
            base = base[:-len('.nii')]
        return [
            base + '.txt',
            base + '_CodeBook.txt',
            base + '_codebook.txt',
            base + '_labels.txt',
        ]

    def _build_atlas_lut(self, unique_labels):
        """
        Build a (max_label + 1, 4) uint8 RGBA LUT with a deterministic
        HSV-cycled palette. Row 0 and any label not present in the atlas
        stay transparent. Sized so np.take(lut, atlas_volume, axis=0)
        works directly — same shape contract as fileInfo['custom_lut']
        after the background-row insertion that add_overlay_with_transparency
        performs.
        """
        import colorsys

        max_label = int(unique_labels.max())
        lut = np.zeros((max_label + 1, 4), dtype=np.uint8)
        alpha_byte = int(self.brain_nav.alpha * 255)

        # Deterministic colour-cycling. Use a golden-ratio hue step so adjacent
        # ROIs get visually distinct colours without us having to randomise.
        golden = 0.61803398875
        for i, lbl in enumerate(unique_labels.tolist()):
            h = (i * golden) % 1.0
            r, g, b = colorsys.hsv_to_rgb(h, 0.75, 0.95)
            lut[int(lbl)] = [int(r * 255), int(g * 255), int(b * 255), alpha_byte]
        return lut

    def _align_atlas_to_template(self, atlas_img, template_image):
        """
        Resample atlas_img onto template_image's grid via the shared
        align_label_volume helper, then round-trip the resampled volume
        through int32 to drop any float drift from nearest-neighbour
        resampling. The int cast is the only thing user atlases need that
        the AAL2 path doesn't — AAL2 stores its data as float.
        """
        rtr_img = ImageProcessing.align_label_volume(template_image, atlas_img)
        return np.ascontiguousarray(
            np.round(rtr_img.get_fdata()).astype(np.int32)
        )

    def load_atlases(self, image, file_nr_template):
        """
        Load and align atlas data with the given template image.
        'key' can be:
            - an integer: for template-only alignment (file_nr_template)
            - a tuple: ('data_as_template', file_nr) for special case
        """
        atlasInfo = {
            'image': None,
            'data': None,
            'codebook': None
        }

        # load atlas and codebook - hardcoded for now
        atlas_path                  = os.path.join(get_package_dir(), 'public', 'atlases', 'AAL2', 'AAL2.nii')
        codebook_path               = os.path.join(get_package_dir(), 'public', 'atlases', 'AAL2', 'AAL2_CodeBook.txt')
        atlas_img                   = nib.load(atlas_path)
        atlas_img                   = nib.as_closest_canonical(atlas_img)

        # align + transpose + rotate (shared with the user-atlas path)
        rtr_atlas_img = ImageProcessing.align_label_volume(image, atlas_img)

        # codebook (shared parser; identical logic to the previous inline loop)
        codebook = NiftiLoader.parse_atlas_codebook(codebook_path)

        # atlasInfo['image'] = rtr_atlas_img
        atlasInfo['data'] = np.ascontiguousarray(rtr_atlas_img.get_fdata())
        atlasInfo['codebook'] = codebook

        self.brain_nav.atlasInfo[file_nr_template] = atlasInfo

        # return atlasInfo


    def load_overlay(self, file_path):
        try:
            # Check the file type and add the fileInfo to the instance
            # in check_file_type the data is transposed. So ARI routine is run
            # only on transposed data. This was done to align it with the R routine so
            # i could compare numbers.
            self.check_file_type(file_path)

        except Exception as e:
            self.brain_nav.message_box.error(
                f"Failed to load overlay: {e}", exc_info=True
            )
            return None


    def check_file_type(self, file_path):
        """
        Creates and starts to fill fileInfo

        This function determines the type of the NIfTI file provided. It initializes file-type properties and reads the file's header
        to extract information about the data it contains. This includes the statistical type (e.g., t-map, z-map, p-map), degrees 
        of freedom if applicable, and the validity of the file. 

        The function performs the following steps:
        1. Initialize the file-type properties with default values.
        2. Load the NIfTI data from the given file path.
        3. Check if the data was loaded successfully and update the validity status.
        4. Extract and store the header information.
        5. Determine the type of statistical map based on the `intent_code` or `descrip` field in the header.
        6. If available, extract the degrees of freedom from the header description.
        7. Set the appropriate type for selection in a dropdown menu.
        8. Store the processed file-type information in the brain_nav instance.

        This function helps in identifying the nature of the data in the NIfTI file, which is crucial for subsequent analysis and 
        visualization steps in the application.
        """
        # Initialize file-type properties
        fileInfo = {
            'type': 'u',
            'df': 0,
            # 'twosided': None,
            'valid': False,
            'selected': 'unknown',
            'filename': os.path.basename(file_path),
            'full_path': file_path,
            'header': None,
            'data': None,
            'mask': None,
            'grad_map': None,
            'newAffine': None,
            'original_orientation': None
        }

        try:
            # Load the overlay image
            data = nib.load(file_path)
            fileInfo['valid'] = True
        except Exception as e:
            self.brain_nav.message_box.error(
                f"Failed to load file: {e}", exc_info=True
            )
            return
        
        file_nr = self.brain_nav.file_nr

        orient = nib.orientations.aff2axcodes(data.affine)
        fileInfo['original_orientation'] = orient
        
        print(f"Original data orientation: {orient}")

        # Reorient to RAS
        # Code    Label      Meaning
        #  0      unknown    sform not defined
        #  1      scanner    RAS+ in scanner coordinates
        #  2      aligned    RAS+ aligned to some other scan
        #  3      talairach  RAS+ in Talairach atlas space
        #  4      mni        RAS+ in MNI atlas space
        # rasCode = data.header['sform_code']

        data = nib.as_closest_canonical(data)

        # Read in header to determine statistic type
        header = data.header
        affine = data.affine

        orient = nib.orientations.aff2axcodes(affine)
        print(f"Switched data orientation to: {orient}")

        # Ensure the data is in C-contiguous format
        fileInfo['data'] = np.ascontiguousarray(data.get_fdata())
        # fileInfo['data'] = data.get_fdata()

        # Store original dimensions before transposing
        fileInfo['original_data_dimensions'] = fileInfo['data'].shape

        # We need this transpose for the cpp computations to work. 
        # tr_image = ImageProcessing.transpose_image(data)
        # fileInfo['data'] = tr_image.get_fdata()

        # Analysis mask: voxels that are neither NaN nor exactly zero. This is
        # the R ARIbrain app's autoMask rule (menu2.R), and reproduces R's
        # in-mask voxel set exactly. Most packages (FSL, SPM) write 0 outside
        # the brain rather than NaN, so a NaN-only mask selected the whole
        # volume: ~70-80% of every analysis was empty space entered as p=1
        # hypotheses, inflating m and weakening every TDP bound (z.nii:
        # whole-brain TDP 0.0439 with NaN-only, 0.1978 with this rule). For a
        # p-map with a zero-filled background it was worse: those voxels
        # entered as p=0 and overstated results. See docs/MASKING_FIX_PLAN.md.
        # A different mask can be applied afterwards (apply_analysis_mask).
        fileInfo['mask'] = NiftiLoader.auto_mask(fileInfo['data'])
        fileInfo['mask_source'] = dict(AUTO_MASK_SOURCE)

        # transposed_affine = tr_image.affine
        # print("Updated affine after reordering axes:\n", transposed_affine)

        # Update the header to reflect the new affine
        # new_img = nib.Nifti1Image(fileInfo['data'], affine=transposed_affine, header=header)
        # new_img = tr_image

        # fileInfo['raw_overlay_Tr'] = new_img
        # fileInfo['header'] = new_img.header
        # fileInfo['transposed_affine'] = transposed_affine

        fileInfo['header'] = header
        fileInfo['affine'] = affine
        fileInfo['sform'] = data.get_sform()


        if file_nr == 0:
            # If this is the first file (the one chosen in the welcome overlay) we already have
            # this data so we retrieve it here. 
            fileInfo['type'] = self.brain_nav.start_input['file_type']
        else:
            # If it's a file that was uploaded later >1 we rerun the routine
            # Set type based on intent_code
            intent_code = header.get_intent()[0]
            if intent_code:
                if intent_code == 't test':
                    fileInfo['type'] = 't'
                elif intent_code == 'f test':
                    fileInfo['type'] = 'f'
                elif intent_code == 'z score':
                    fileInfo['type'] = 'z'
                elif intent_code == 'p-value':
                    fileInfo['type'] = 'p'
                else:
                    ftype, tdf = self.ask_for_map_type(fileInfo)
                    fileInfo['type'] = ftype
                    self.brain_nav.input['tdf'] = tdf
                
                print(f"Determined intent_code: {fileInfo['type']}")
            else:
                # Determine type based on description
                descrip = header['descrip'].tostring().decode('utf-8')
                try:
                    if "SPM{T" in descrip:
                        fileInfo['type'] = 't'
                    else:
                        # If description-based determination fails, ask for map type
                        ftype, tdf = self.ask_for_map_type(fileInfo)
                        fileInfo['type'] = ftype
                        self.brain_nav.input['tdf'] = tdf
                        
                    print(f"Determined descrip: {fileInfo['type']}")

                    # Extract degrees of freedom from the description
                    try:
                        df = float(descrip.split("[")[1].split("]")[0])
                        self.brain_nav.input['tdf'] = df
                        self.brain_nav.message_box.info(
                            f"Determined df: {self.brain_nav.input['tdf']}"
                        )
                    except (IndexError, ValueError):
                        self.brain_nav.message_box.warn(
                            "Could not determine degrees of freedom from the description."
                        )
                except Exception as e:
                    self.brain_nav.message_box.warn(
                        f"Could not determine map type from description: {e}"
                    )
                    ftype, tdf = self.ask_for_map_type(fileInfo)
                    fileInfo['type'] = ftype
                    self.brain_nav.input['tdf'] = tdf


        # # hard code zmap for testing, test file returns u
        # fileInfo['type'] = 'z' 

        self.brain_nav.fileInfo[file_nr] = fileInfo
        self.log_analysis_mask(file_nr)

        # If a user atlas is already loaded, give this statmap its analysis
        # grid straight away. Otherwise a statmap uploaded after an atlas
        # would have no 'atlas_on_analysis_grid' and Run would bail on every
        # ROI without the user having done anything wrong.
        if getattr(self.brain_nav, 'userAtlasInfo', None):
            self.align_atlas_to_analysis_grids(file_nr)

    def ask_for_map_type(self, fileInfo):
        # Open a dialog to ask the user to select the map type
        items = ['t-map', 'z-map', 'p-map']
        ftype = None
        tdf = None
        item, ok = QInputDialog.getItem(self.brain_nav, "Select Map Type", 
                                        "Map type not recognized. Please select the map type:", 
                                        items, 0, False)
        if ok and item:
            if item == 't-map':
                ftype = 't'
            elif item == 'z-map':
                ftype = 'z'
            elif item == 'p-map':
                ftype = 'p'
        else:
            QMessageBox.warning(self.brain_nav, "Selection Required", "Map type selection is required.")
        
        if ftype == 't':
            df, ok = QInputDialog.getInt(self.brain_nav, "Degrees of Freedom", "Enter the degrees of freedom:", 1, 1, 100)
            if ok:
                tdf = df
                print(f"Degrees of Freedom: {df}")
            else:
                print("User cancelled the input")
        
        return ftype, tdf
    

    # def get_preferred_affine(img):
    #     header = img.header
    #     qform_code = header.get('qform_code', 0)
    #     sform_code = header.get('sform_code', 0)
        
    #     print("qform_code:", qform_code)
    #     print("sform_code:", sform_code)
        
    #     # Prefer the sform if it's set (nonzero)
    #     if sform_code > 0:
    #         affine = img.get_sform()
    #         print("Using sform.")
    #     elif qform_code > 0:
    #         affine = img.get_qform()
    #         print("Using qform.")
    #     else:
    #         affine = img.affine
    #         print("Using the default affine.")
    #     return affine

    # def load_and_reorient(file_path, desired_order=('R', 'A', 'S')):
    #     # Load the image
    #     img = nib.load(file_path)
        
    #     # Determine the best affine using the header codes
    #     preferred_affine = NiftiLoader.get_preferred_affine(img)
        
    #     # Force the image to use the preferred affine for both qform and sform
    #     img.set_sform(preferred_affine)
    #     img.set_qform(preferred_affine)
        
    #     # Reorient the image to canonical (usually RAS)
    #     canonical_img = nib.as_closest_canonical(img)
        
    #     # Get the orientation codes (e.g., ('R','A','S') for canonical)
    #     orientation = io_orientation(canonical_img.affine)
    #     axcodes = ornt2axcodes(orientation)
    #     print("Canonical orientation:", axcodes)
        
    #     return canonical_img

    # def load_and_prepare(file_path, desired_order=('R', 'A', 'S')):
    #     # Load the image and reorient to canonical (RAS)
    #     image = nib.load(file_path)
    #     image = nib.as_closest_canonical(image)
        
    #     # Check current orientation using the affine
    #     current_axcodes = ornt2axcodes(io_orientation(image.affine))
    #     print("Image is in orientation:", current_axcodes)
        
    #     # If current orientation doesn't match desired_order, compute the necessary reorientation
    #     if current_axcodes != desired_order:
    #         # Determine the transformation to get to desired_order
    #         # nib.orientations.ornt_transform can compute the needed reorientation.
    #         from nibabel.orientations import axcodes2ornt, ornt_transform, apply_orientation
    #         current_ornt = axcodes2ornt(current_axcodes)
    #         desired_ornt = axcodes2ornt(desired_order)
    #         transform = ornt_transform(current_ornt, desired_ornt)
    #         data = image.get_fdata()
    #         reoriented_data = apply_orientation(data, transform)
    #     else:
    #         reoriented_data = image.get_fdata()
        
    #     # Now, if your UI expects a particular order (e.g., (sagittal, coronal, axial) = (0,1,2))
    #     # you might still need to transpose the data:
    #     data_out = reoriented_data.T  # adjust if needed
        
    #     return data_out, image.affine




 
