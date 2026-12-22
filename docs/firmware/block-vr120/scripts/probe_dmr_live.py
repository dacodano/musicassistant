#!/usr/bin/env python3
"""Read-only LAN diagnostic for VR-120 DMR services, no dependencies.

Run on the same LAN as the radio (NOT the cloud analysis machine):
  python3 probe_dmr_live.py 192.0.2.31 --seconds 60 > vr120-live.jsonl
Optionally supply --description http://192.0.2.31:PORT/path if
SSDP discovery is unavailable. Opt-in --fsapi reads six play.info nodes;
the PIN can be supplied interactively using --ask-pin if needed.
No SOAP setters, stream opens, subscriptions, or FSAPI writes.
Output includes current URI/metadata, which can contain private URLs.
Review before sharing the log.
"""
import argparse
import getpass
import ipaddress
import json
import socket
import time
from urllib.parse import urljoin, urlsplit, urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
import xml.etree.ElementTree as ET

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected redirect blocked")

OPENER=build_opener(ProxyHandler({}),NoRedirect())
LIMIT=2_000_000

def local(tag): return tag.rsplit("}",1)[-1]
def children(elem, tag): return [e for e in elem if local(e.tag)==tag]
def child(elem, tag):
    return next((e.text or "" for e in elem if local(e.tag)==tag), "")
def emit(**values):
    print(json.dumps({"timestamp":time.time(),**values},ensure_ascii=False),flush=True)

def validate(url, ip):
    u=urlsplit(url)
    if u.scheme not in ("http","https") or u.hostname!=ip or u.username or u.password:
        raise ValueError("URL is not on the selected device")
    return url

def request(url, ip, body=None, headers=None):
    validate(url,ip)
    with OPENER.open(Request(url,data=body,headers=headers or {}),timeout=4) as r:
        out=r.read(LIMIT+1)
    if len(out)>LIMIT: raise ValueError("Response exceeds size limit")
    return ET.fromstring(out)

def discover(ip):
    # Discover renderers via standard SSDP on the local network.
    message=("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
             'MAN: "ssdp:discover"\r\nMX: 2\r\n'
             "ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n").encode()
    found=set()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.settimeout(0.35)
        sock.sendto(message,("239.255.255.250",1900))
        end=time.monotonic()+3
        while time.monotonic()<end:
            try: raw, peer=sock.recvfrom(65535)
            except TimeoutError: continue
            if peer[0]!=ip: continue
            for line in raw.decode("iso-8859-1").splitlines():
                if line.lower().startswith("location:"):
                    found.add(validate(line.split(":",1)[1].strip(),ip))
    return sorted(found)

def services(location, ip):
    root=request(location,ip)
    base=next((e.text for e in root if local(e.tag)=="URLBase" and e.text),location)
    validate(base,ip)
    emit(event="description",url=location,devices=[
        {"type":child(e,"deviceType"),"name":child(e,"friendlyName")}
        for e in root.iter() if local(e.tag)=="device"])
    for elem in root.iter():
        if local(elem.tag)!="service": continue
        service=child(elem,"serviceType")
        scpd=validate(urljoin(base,child(elem,"SCPDURL")),ip)
        control=validate(urljoin(base,child(elem,"controlURL")),ip)
        try:
            root2=request(scpd,ip)
            actions={child(a,"name"):[
                {"name":child(c,"name"),"direction":child(c,"direction"),
                 "state_variable":child(c,"relatedStateVariable")}
                for c in a.iter() if local(c.tag)=="argument"]
                for a in root2.iter() if local(a.tag)=="action"}
            emit(event="service",service=service,scpd=scpd,control=control,actions=actions)
            yield service,control,actions
        except Exception as exc:
            emit(event="scpd_error",service=service,error=str(exc))

def soap(control, service, action, ip):
    if action not in ("GetMediaInfo","GetPositionInfo","GetTransportInfo"):
        raise ValueError("Not a read-only action in the allowlist")
    envelope=ET.Element("{http://schemas.xmlsoap.org/soap/envelope/}Envelope")
    body=ET.SubElement(envelope,"{http://schemas.xmlsoap.org/soap/envelope/}Body")
    node=ET.SubElement(body,f"{{{service}}}{action}")
    ET.SubElement(node,"InstanceID").text="0"
    result=request(control,ip,ET.tostring(envelope,encoding="utf-8",xml_declaration=True),
                   {"Content-Type":"text/xml; charset=utf-8","SOAPAction":f'"{service}#{action}"'})
    response=next(e for e in result.iter() if local(e.tag)==action+"Response")
    return {local(e.tag):e.text for e in response}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip",type=lambda s:str(ipaddress.IPv4Address(s)))
    parser.add_argument("--description")
    parser.add_argument("--seconds",type=float,default=0,help="poll duration, zero = inventory only")
    parser.add_argument("--interval",type=float,default=2)
    parser.add_argument("--fsapi",action="store_true")
    parser.add_argument("--ask-pin",action="store_true")
    args=parser.parse_args()
    if args.seconds<0 or args.interval<1: parser.error("non-negative seconds and interval >=1")
    pin=getpass.getpass("FSAPI PIN: ") if args.ask_pin else ""
    if args.ask_pin and not args.fsapi: parser.error("--ask-pin requires --fsapi")
    locations=[validate(args.description,args.ip)] if args.description else discover(args.ip)
    if not locations: parser.exit(2,"No matching SSDP response. Supply --description if known.\n")
    av=[]
    for url in locations:
        for service,control,actions in services(url,args.ip):
            if ":service:AVTransport:" in service: av.append((service,control,actions))
    if args.seconds==0: return
    deadline=time.monotonic()+args.seconds
    while time.monotonic()<deadline:
        started=time.monotonic()
        for service,control,actions in av:
            for action in ("GetMediaInfo","GetPositionInfo","GetTransportInfo"):
                if action not in actions: continue
                try: emit(event="soap",action=action,result=soap(control,service,action,args.ip))
                except Exception as exc: emit(event="soap_error",action=action,error=str(exc))
        if args.fsapi:
            for attr in ("name","artist","album","text","graphicuri","duration"):
                url=f"http://{args.ip}/fsapi/GET/netremote.play.info.{attr}"
                if pin: url+="?"+urlencode({"pin":pin})
                try:
                    root=request(url,args.ip)
                    emit(event="fsapi",attribute=attr,result=ET.tostring(root,encoding="unicode"))
                except Exception as exc:
                    # Do not expose PIN in diagnostics.
                    emit(event="fsapi_error",attribute=attr,error=type(exc).__name__)
        time.sleep(max(0,args.interval-(time.monotonic()-started)))

if __name__=="__main__": main()
