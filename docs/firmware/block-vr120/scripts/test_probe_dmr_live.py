"""Offline diagnostic tests: fixture HTTP XML, no real device."""
import contextlib
import io
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import probe_dmr_live as probe

IP="192.0.2.31"
BASE=f"http://{IP}"
SERVICE="urn:schemas-upnp-org:service:AVTransport:1"

class ProbeTest(unittest.TestCase):
    def test_inventory(self):
        description=ET.fromstring(f"""<root xmlns="urn:schemas-upnp-org:device-1-0">
            <device><deviceType>MediaRenderer</deviceType><friendlyName>Fixture</friendlyName>
            <serviceList><service><serviceType>{SERVICE}</serviceType>
            <SCPDURL>/avt.xml</SCPDURL><controlURL>/avt</controlURL>
            </service></serviceList></device></root>""")
        scpd=ET.fromstring("""<scpd><actionList><action><name>GetPositionInfo</name>
            <argumentList><argument><name>TrackURI</name><direction>out</direction>
            <relatedStateVariable>CurrentTrackURI</relatedStateVariable></argument>
            </argumentList></action></actionList></scpd>""")
        with patch.object(probe,"request",side_effect=[description,scpd]) as request:
            with contextlib.redirect_stdout(io.StringIO()):
                rows=list(probe.services(BASE+"/device.xml",IP))
            self.assertEqual(rows[0][1],BASE+"/avt")
            self.assertEqual(rows[0][2]["GetPositionInfo"][0]["name"],"TrackURI")
            self.assertEqual(request.call_count,2)

    def test_soap_read_only(self):
        response=ET.fromstring("<Envelope><Body><GetPositionInfoResponse><TrackURI>test</TrackURI></GetPositionInfoResponse></Body></Envelope>")
        with patch.object(probe,"request",return_value=response) as request:
            self.assertEqual(probe.soap(BASE+"/avt",SERVICE,"GetPositionInfo",IP),{"TrackURI":"test"})
            sent=ET.fromstring(request.call_args.args[2])
            self.assertEqual(next(e for e in sent.iter() if probe.local(e.tag)=="InstanceID").text,"0")
            with self.assertRaises(ValueError):
                probe.soap(BASE+"/avt",SERVICE,"SetAVTransportURI",IP)
            self.assertEqual(request.call_count,1)

    def test_device_only(self):
        for url in ("http://example.org/", "file:///etc/passwd",f"http://user@{IP}/"):
            with self.assertRaises(ValueError): probe.validate(url,IP)

if __name__=="__main__": unittest.main()
