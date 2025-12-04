import numpy as np
import pyqtgraph as pg
from qtpy.QtWidgets import QTabWidget, QSplitter

from xicam.core import msg, threads
from xicam.gui.widgets.imageviewmixins import XArrayView, CrosshairROI
from xicam.plugins import GUIPlugin, GUILayout


class CrosshairBlend(XArrayView, CrosshairROI):
    pass


class ScanViewer(QSplitter):
    def __init__(self):
        super().__init__()

        # setup left
        self.tab_widget = QTabWidget()
        self.image_viewer = CrosshairBlend()
        self.plot_viewer = pg.PlotWidget()
        self.tab_widget.addTab(self.image_viewer, 'Image')
        self.tab_widget.addTab(self.plot_viewer, 'Scatter')
        self.addWidget(self.tab_widget)

        self.image_viewer.crosshair.sigMoved.connect(self.set_crosshair)

        # setup right
        self.frame_viewer = XArrayView()
        self.roi = pg.RectROI(pos=(0, 0), size=(1, 1))
        self.roi.setVisible(False)
        self.frame_viewer.view.addItem(self.roi)
        self.addWidget(self.frame_viewer)

        self.roi.sigRegionChangeFinished.connect(self.set_roi)

    def set_catalog(self, run_catalog):
        self.catalog = run_catalog
        primary_stream = self.catalog.primary.to_dask()
        self.primary_data = np.asarray(primary_stream['PI_MTE3_image'])

        if not self.roi.isVisible():
            self.roi.show()
            self.roi.setSize(primary_stream['PI_MTE3_image'].shape[-2:])

        self.set_independent((0, 0))

    def set_crosshair(self, point):
        self.set_independent((point.x(), point.y()))

    def set_independent(self, pos):
        shape = self.catalog.metadata['start']['shape']
        if shape[1] > pos[0] >= 0 and shape[0] > pos[1] >= 0:
            frame = int(pos[0]*shape[0])+int(pos[1])
            self.frame_viewer.setImage(np.squeeze(self.primary_data[frame], axis=0))
        else:
            self.frame_viewer.clear()

    def set_roi(self, roi: pg.RectROI):
        dimensions = [dim_names[0] for dim_names, stream_name in self.catalog.metadata['start']['hints']['dimensions']]
        shape = self.catalog.metadata['start']['shape']
        roi_min_x, roi_min_y = roi.pos()
        roi_max_x, roi_max_y = roi.size() + roi.pos()
        sliced_data = self.primary_data[:, :, int(roi_min_x):int(roi_max_x), int(roi_min_y):int(roi_max_y)]
        reduced_data = np.average(np.asarray(sliced_data), axis=(-1, -2, -3))
        reshaped_data = reduced_data.reshape(*shape)
        self.image_viewer.setImage(reshaped_data)

    def clear(self):
        self.frame_viewer.clear()
        self.image_viewer.clear()
        self.plot_viewer.clear()

class ScanViewerPlugin(GUIPlugin):
    name = "Scan Viewer"

    def __init__(self):
        self.scan_viewer = ScanViewer()
        self.stages = {
            "Viewer": GUILayout(center=self.scan_viewer),
        }
        super(ScanViewerPlugin, self).__init__()

        from databroker import Broker
        # threads.invoke_as_event(self.appendCatalog, Broker.named('local').v2['b374'])

    def appendCatalog(self, run_catalog, **kwargs):
        self.clear()

        try:
            msg.showMessage(f"Loading image for {run_catalog.name}")
            self.scan_viewer.set_catalog(run_catalog)
        except Exception as e:
            msg.logError(e)
            msg.showMessage("Unable to display: ", str(e))

    def clear(self):
        self.scan_viewer.clear()
