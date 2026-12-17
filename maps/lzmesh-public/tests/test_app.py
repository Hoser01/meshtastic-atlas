import unittest
from unittest.mock import patch

import app as map_app


class PublicMapTests(unittest.TestCase):
    def setUp(self):
        self.client = map_app.app.test_client()

    def test_map_includes_opt_in_tour_and_rf_atlas_link(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('id="startTourBtn"', page)
        self.assertIn('id="tour"', page)
        self.assertIn('data-tour="atlas-link"', page)
        self.assertIn('href="https://atlas.lzmesh.com/"', page)
        self.assertIn('<svg viewBox="0 0 24 24"', page)

    def test_map_includes_persisted_text_scale_and_theme_controls(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('id="fontScale"', page)
        self.assertIn('min="70" max="130" step="5"', page)
        self.assertIn("lzmesh-ui-scale-v1", page)
        self.assertIn("lzmesh-theme", page)
        self.assertIn('id="themeBtn"', page)
        self.assertIn('data-theme="light"', page)
        self.assertIn("setBaseMap(next)", page)
        self.assertIn("text-halo-width',0", page)
        self.assertNotIn("icon-image':'label-plate'", page)
        self.assertIn("circle-radius',['step',['get','age'],4.25,30,3.85,1440,3.5]", page)
        self.assertIn("circle-stroke-color':'#071116'", page)
        self.assertIn("circle-stroke-color',light?['get','color']:'#70d6ff'", page)
        self.assertIn("style.colorScheme=next", page)
        self.assertIn("text-color',['get','source_color']", page)
        self.assertIn("style.cursor='crosshair'", page)
        self.assertIn("initialTheme=document.documentElement.dataset.theme", page)
        self.assertIn("className:'node-hover-popup'", page)
        self.assertIn("p.name||''", page)
        self.assertIn("--mixed:#2878b8", page)
        self.assertIn("mixed:'#2878b8'", page)
        self.assertIn("circle-color',light?'rgba(40,120,184,.72)':'#17242a'", page)
        self.assertIn("text-color',light?'#ffffff':'#e8f0f1'", page)
        self.assertIn("configureSummaryHeader()", page)
        self.assertIn("id='statThreeDay'", page)
        self.assertIn("id='statNinety'", page)
        self.assertIn("s.three_day", page)
        self.assertNotIn("s.all", page)
        self.assertIn("s.three_day??state.nodes.filter(n=>Number(n.ageMin)<=4320).length", page)
        self.assertIn("card.title=listLabelOf(node)", page)
        self.assertIn("nodeListObserver", page)
        self.assertIn("const initializeMapLayers=()=>{addDataLayers();setBaseMap(document.documentElement.dataset.theme||'dark')}", page)
        self.assertIn("text-field':'◆','text-font':['Open Sans Bold'],'text-size':14", page)
        self.assertIn("text-color':['get','age_color'],'text-halo-color':'#071116','text-halo-width':1", page)
        self.assertIn("age_color:ageColorMinutes((Date.now()-Date.parse(o.last_observed_at||''))/60000)", page)
        self.assertIn("text-color',light?'#b45309':'#ff9a4d'", page)
        self.assertIn(".collector-popup .maplibregl-popup-content", page)
        self.assertIn("className:'collector-popup'", page)
        self.assertIn("grid-template-columns:minmax(0,1fr) minmax(0,1fr)", page)
        self.assertIn("overflow-wrap:anywhere", page)
        self.assertIn("lastSeenText=lastSeen&&!Number.isNaN(lastSeen.getTime())?`${esc(lastSeen.toLocaleDateString())}<br>${esc(lastSeen.toLocaleTimeString())}`:'—'", page)
        self.assertIn('style="background:#67ea94"', page)
        self.assertIn('style="background:#f4a259"', page)
        self.assertIn('style="background:#ff6b72"', page)
        self.assertIn(".legend-dot.collector{border-radius:1px;transform:rotate(45deg)}", page)
        self.assertIn('class="legend-dot collector"', page)

    def test_map_supports_node_deep_links(self):
        response = self.client.get("/")
        page = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("params.get('nodeID')", page)
        self.assertIn("params.get('nodeid')", page)
        self.assertIn("applyNodeDeepLink", page)
        self.assertIn('id="mapNotice"', page)
        self.assertIn("focused-node-halo", page)
        self.assertIn("startFocusPulse", page)
        self.assertIn("Math.max(map.getZoom(),12)", page)

    @patch.object(map_app, "fetch_atlas_nodes")
    def test_summary_counts_age_windows(self, fetch_nodes):
        fetch_nodes.return_value = {
            "live": {"ageMin": 10},
            "day": {"ageMin": 300},
            "ninety": {"ageMin": 10_000},
            "old": {"ageMin": 200_000},
        }

        response = self.client.get("/new/summary")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"live": 1, "day": 2, "three_day": 3, "ninety": 3},
        )

    @patch.object(map_app, "fetch_atlas_nodes")
    def test_node_feed_filters_and_limits_fields(self, fetch_nodes):
        fetch_nodes.return_value = {
            "!1": {
                "id": "!1",
                "name": "Example",
                "lat": 37.1,
                "lng": -93.2,
                "ageMin": 20,
                "private": "must not leak",
            },
            "!2": {"id": "!2", "ageMin": 31},
        }

        response = self.client.get("/new/nodes?period=live")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(list(payload), ["!1"])
        self.assertNotIn("private", payload["!1"])

    def test_invalid_period_is_rejected(self):
        response = self.client.get("/new/nodes?period=forever")
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
