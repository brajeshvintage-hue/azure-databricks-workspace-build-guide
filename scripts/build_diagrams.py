"""Build original topology-first Azure diagrams (SVG + editable draw.io + PNG).
Run from the repository root with Python 3; use --png for Inkscape exports.
The service-icon bytes are from the official icon package in diagrams/icons.
"""
from pathlib import Path
from urllib.parse import quote_from_bytes
from html import escape
from xml.etree.ElementTree import Element, SubElement, ElementTree
import argparse, base64, subprocess, hashlib, re, tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "diagrams"
W,H=1600,1000
INK="#172B3A"; MUTED="#435766"; AZ="#0078D4"; BORDER="#7999B2"; GRAY="#536575"; TEAL="#0B817D"
PALE="#F4FAFF"; LIGHT="#F7F9FB"; GREEN="#ECF8F6"; PURPLE="#F5F3FA"
DASH={"config":None,"auth":"8 6","data":None}
WEIGHT={"config":1.7,"auth":2.1,"data":3.4}
DIAGRAMS=[]
def esc(s):
    return escape(str(s),quote=True)

class Diagram:
    def __init__(self,name,title,subtitle,note):
        self.name,self.title,self.subtitle,self.note=name,title,subtitle,note
        self.bg=[];self.lines=[];self.front=[]
        self.mx=Element("mxfile",{"host":"app.diagrams.net","compressed":"false"})
        d=SubElement(self.mx,"diagram",{"name":title,"id":name})
        self.model=SubElement(d,"mxGraphModel",{"page":"1","pageWidth":str(W),"pageHeight":str(H),"pageScale":"1","grid":"1","gridSize":"10","background":"#ffffff","dx":str(W),"dy":str(H)})
        self.root=SubElement(self.model,"root")
        SubElement(self.root,"mxCell",{"id":"0"});SubElement(self.root,"mxCell",{"id":"1","parent":"0"})
        self.cells={"bg":[],"lines":[],"front":[]};self.counter=1
        self.label(45,50,title,34,weight="700",align="start",width=1500)
        self.label(45,81,subtitle,19,color=MUTED,align="start",width=1500)
        self.bg.append('<line x1="45" y1="100" x2="1555" y2="100" stroke="#CBD5DD" stroke-width="1.2"/>')
    def cell(self,layer,x,y,w,h,v,style,ident=None):
        self.counter+=1
        c=Element("mxCell",{"id":ident or "c"+str(self.counter),"value":v,"style":style,"vertex":"1","parent":"1"})
        SubElement(c,"mxGeometry",{"x":str(x),"y":str(y),"width":str(w),"height":str(h),"as":"geometry"})
        self.cells[layer].append(c);return c.attrib["id"]
    def label(self,x,y,t,size=18,weight="400",color=INK,align="middle",width=None,layer="front",background=False,ident=None):
        # y is SVG baseline, labels live on a separate editable text shape.
        w=width or max(36,len(t)*size*.56+18)
        anchor={"middle":"middle","start":"start","end":"end"}[align]
        left=x-w/2 if align=="middle" else (x if align=="start" else x-w)
        dst=getattr(self,layer)
        if background:
            dst.append(f'<rect x="{left}" y="{y-size+1}" width="{w}" height="{size+7}" rx="3" fill="white" opacity=".97"/>')
        dst.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{esc(t)}</text>')
        just={"middle":"center","start":"left","end":"right"}[align]
        self.cell(layer,left,y-size-2,w,size+7,t,f'text;html=0;fontSize={size};fontFamily=Arial;align={just};verticalAlign=middle;whiteSpace=wrap;overflow=visible;strokeColor=none;fontColor={color};fontStyle={1 if weight=="700" else 0};fillColor={"#ffffff" if background else "none"};spacing=0;',ident)
    def group(self,x,y,w,h,title,kind="rg",icon=None,sub=None):
        style={
            "subscription":("#FFFFFF","#7890A4",1.4,"8 5"),
            "rg":("#FFFFFF","#A4B5C2",1.2,"4 4"),
            "vnet":(PALE,AZ,1.7,None),
            "subnet":("#FFFFFF","#86A9C5",1.3,None),
            "vendor":(LIGHT,"#728294",1.5,"8 5"),
            "tenant":("#FFFFFF","#7D86A5",1.5,"7 5"),
            "external":("#FFFFFF","#9AA9B1",1.4,"5 4"),
            "logical":("#FFFFFF","#94A7B6",1.2,"4 4"),
        }[kind]
        fill,stroke,sw,dash=style
        da=f' stroke-dasharray="{dash}"' if dash else ""
        self.bg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{da}/>')
        self.cell("bg",x,y,w,h,"",f'rounded=0;fillColor={fill};strokeColor={stroke};strokeWidth={sw};dashed={1 if dash else 0};')
        ox=x+12
        if icon:
            self.icon(icon,x+11,y+9,23,layer="front");ox=x+44
        self.label(ox,y+25,title,17,"700",AZ if kind=="vnet" else INK,"start",width=w-(ox-x)-10)
        if sub:self.label(ox,y+47,sub,14,color=MUTED,align="start",width=w-(ox-x)-10)
    def icon(self,icon,x,y,size,layer="front"):
        data=(OUT/"icons"/(icon+".svg")).read_bytes()
        uri="data:image/svg+xml;base64,"+base64.b64encode(data).decode()
        getattr(self,layer).append(f'<image x="{x}" y="{y}" width="{size}" height="{size}" preserveAspectRatio="xMidYMid meet" xlink:href="{uri}"/>')
        # mxGraph styles cannot include literal semicolons in data URI.
        # Percent-encoded XML preserves original icon bytes when decoded.
        drawuri="data:image/svg+xml,"+quote_from_bytes(data,safe="")
        self.cell(layer,x,y,size,size,"",f'shape=image;image={drawuri};imageAspect=1;aspect=fixed;verticalLabelPosition=bottom;verticalAlign=top;')
    def node(self,x,y,ico,title,*details,size=56,width=220):
        self.icon(ico,x-size/2,y,size)
        if isinstance(title,str):title=(title,)
        by=y+size+23
        for i,s in enumerate(title):self.label(x,by+i*21,s,18,"700",width=width)
        by+=len(title)*21
        for i,s in enumerate(details): self.label(x,by+i*18,s,15,color=MUTED,width=width)
    def logical(self,x,y,w,h,title,*details,fill="#FFFFFF",stroke="#9BABBA"):
        self.front.append(f'<rect x="{x-w/2}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
        self.cell("front",x-w/2,y,w,h,"",f'rounded=1;arcSize=6;fillColor={fill};strokeColor={stroke};strokeWidth=1.3;')
        self.label(x,y+25,title,18,"700",width=w-10)
        for i,s in enumerate(details):self.label(x,y+48+i*18,s,15,color=MUTED,width=w-10)
    def edge(self,pts,kind="config",label=None,at=None,both=False,arrow=True):
        # Explicit orthogonal paths, editable as waypoints in Draw.io.
        assert all(x1==x2 or y1==y2 for (x1,y1),(x2,y2) in zip(pts,pts[1:])),(self.name,pts)
        da=f' stroke-dasharray="{DASH[kind]}"' if DASH[kind] else ""
        end=' marker-end="url(#arrow)"' if arrow else ""
        begin=' marker-start="url(#arrow)"' if both else ""
        self.lines.append(f'<polyline points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="none" stroke="{GRAY}" stroke-width="{WEIGHT[kind]}" stroke-linejoin="round"{da}{begin}{end}/>')
        self.counter+=1
        c=Element("mxCell",{"id":"c"+str(self.counter),"edge":"1","parent":"1","style":f'edgeStyle=segmentEdgeStyle;rounded=0;strokeColor={GRAY};strokeWidth={WEIGHT[kind]};dashed={1 if DASH[kind] else 0};startArrow={"block" if both else "none"};endArrow={"block" if arrow else "none"};endFill=1;startFill=1;'})
        geo=SubElement(c,"mxGeometry",{"relative":"1","as":"geometry"})
        SubElement(geo,"mxPoint",{"x":str(pts[0][0]),"y":str(pts[0][1]),"as":"sourcePoint"})
        SubElement(geo,"mxPoint",{"x":str(pts[-1][0]),"y":str(pts[-1][1]),"as":"targetPoint"})
        if len(pts)>2:
            a=SubElement(geo,"Array",{"as":"points"})
            for x,y in pts[1:-1]:SubElement(a,"mxPoint",{"x":str(x),"y":str(y)})
        self.cells["lines"].append(c)
        if label and at:self.label(at[0],at[1],label,15,color=GRAY,background=True)
    def callout(self,x,y,w,title,lines):
        self.label(x,y,title,17,"700",AZ,"start",width=w)
        for i,l in enumerate(lines):self.label(x,y+23+i*21,l,15,color=MUTED,align="start",width=w)
    def save(self):
        # Shared legend, not an architectural component.
        self.bg.append('<line x1="45" y1="896" x2="1555" y2="896" stroke="#CBD5DD" stroke-width="1.2"/>')
        for x,k,lab in [(65,"data","Data / network traffic"),(507,"auth","Authentication / authorization"),(1035,"config","Configuration / association")]:
            self.edge([(x,921),(x+70,921)],k)
            self.label(x+83,927,lab,17,color=INK,align="start",width=360)
        self.label(45,960,self.note,16,color=MUTED,align="start",width=1500,ident="legend")
        self.label(45,985,"Original conceptual reference design | Azure icons: Microsoft Azure Architecture Center | Not deployed",13,color=MUTED,align="start",width=1500)
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc"><title id="title">{esc(self.title)}</title><desc id="desc">{esc(self.subtitle+" "+self.note)}</desc><defs><marker id="arrow" viewBox="0 0 12 12" markerWidth="8" markerHeight="8" refX="10" refY="6" orient="auto-start-reverse"><path d="M1 1 L11 6 L1 11 Z" fill="{GRAY}"/></marker></defs><rect width="{W}" height="{H}" fill="white"/><g font-family="Arial, DejaVu Sans, sans-serif">{"".join(self.bg+self.lines+self.front)}</g></svg>'
        (OUT/(self.name+".svg")).write_text(svg,encoding="utf-8")
        for layer in ("bg","lines","front"):
            for c in self.cells[layer]:self.root.append(c)
        ElementTree(self.mx).write(OUT/(self.name+".drawio"),encoding="utf-8",xml_declaration=True)
        DIAGRAMS.append(self)
def D(name,title,subtitle,note):return Diagram(name,title,subtitle,note)



# Genie diagram A: split-plane topology, preserve primary numbered paths.
d=D("A-platform-architecture","Azure Databricks | end-to-end platform architecture","Source: Genie diagram A | private connectivity, identity, governed storage and CI/CD","Conceptual source reconstruction; full numbered flow table and Mermaid definitions are in the transcript.")
d.group(35,125,395,150,"Microsoft Entra ID","tenant")
d.node(125,163,"groups","Persona groups",size=40,width=150)
d.node(315,163,"sp","Service principals","CA / MFA / PIM",size=40,width=190)
d.group(450,125,350,150,"CI/CD","logical")
d.node(530,168,"devops","Azure DevOps",size=40,width=140)
d.logical(705,165,162,75,"Terraform / DAB","Federated identity")
d.group(820,125,745,150,"Databricks-managed account and serverless compute","vendor")
d.node(905,164,"databricks","Account console",size=40,width=170)
d.logical(1110,165,205,77,"Unity Catalog","Regional metastore")
d.logical(1410,165,270,77,"Serverless plane","SQL / jobs / notebooks · NCC")
d.group(35,305,205,525,"Corporate network","external")
d.node(137,364,"users","Users / BI tools",size=54,width=185)
d.logical(137,510,172,72,"Scheduler","REST API / OAuth")
d.logical(137,665,172,76,"On-prem sources","DNS / databases")
d.group(260,305,1000,525,"Azure customer subscription","subscription","subscription")
d.group(280,355,280,445,"Hub VNet","vnet","vnet")
d.node(420,390,"gateway","ER / VPN gateway",size=45,width=250)
d.node(352,517,"private-endpoint",("Front-end /","browser auth PEs"),size=42,width=140)
d.node(487,517,"resolver",("DNS Private","Resolver"),size=42,width=135)
d.node(420,660,"firewall","Azure Firewall","Approved egress",size=45,width=250)
d.group(580,355,380,445,"BU / env spoke VNet","vnet","vnet")
d.group(596,400,348,150,"Delegated compute subnets","subnet")
d.node(681,436,"vm","Host subnet",size=44,width=140)
d.logical(857,440,150,70,"Container subnet","Spark runtime")
d.group(596,570,348,212,"Private endpoint subnet","subnet")
d.node(681,610,"private-endpoint","Back-end PE",size=44,width=157)
d.node(857,610,"private-endpoint",("Storage / KV","SQL PEs"),size=44,width=157)
d.logical(770,713,290,52,"NAT / UDR egress","")
d.group(980,355,260,445,"BU resource group","rg","resource-group")
d.node(1110,395,"storage","UC ADLS Gen2",size=44,width=235)
d.node(1110,511,"mi","Access Connector",size=44,width=235)
d.node(1055,628,"keyvault","Key Vault",size=40,width=110)
d.node(1168,628,"storage",("Workspace","storage"),size=40,width=120)
d.logical(1110,730,220,55,"Synapse / Azure SQL")
d.group(1280,305,285,250,"Databricks control plane","vendor")
d.group(1280,575,285,255,"External services / internet","external")
d.node(1422,388,"databricks",("Control plane","workspace API"),"SCC relay",size=58,width=255)
d.logical(1422,635,240,76,"External SaaS","Snowflake / PyPI / Maven")
d.edge([(191,391),(280,391),(280,412),(397,412)],"data","1 HTTPS",(282,376))
d.edge([(420,435),(420,493),(352,493),(352,517)],"data")
d.edge([(223,545),(331,545)],"data","3 API",(274,531))
d.edge([(373,538),(386,538),(386,485),(570,485),(570,338),(1270,338),(1270,417),(1393,417)],"data")
d.edge([(703,458),(782,458)],"data")
d.edge([(681,480),(681,610)],"data","5 SCC",(681,575))
d.edge([(681,610),(681,558),(963,558),(963,344),(1267,344),(1267,432),(1393,432)],"data")
d.edge([(879,632),(967,632),(967,417),(1088,417)],"data","6 data",(1045,404))
d.edge([(681,525),(573,525),(573,681),(443,681)],"data","7 / 8",(568,667))
d.edge([(420,705),(420,812),(137,812),(137,741)],"data","ER",(269,798))
d.edge([(443,700),(571,700),(571,808),(1270,808),(1270,673),(1302,673)],"data")
d.edge([(1410,242),(1410,287),(1110,287),(1110,395)],"data","9 NCC storage",(1240,279))
d.edge([(1110,242),(1110,298),(1210,298),(1210,533),(1132,533)],"auth","10 storage credential",(1167,297))
d.edge([(1110,511),(1110,439)],"auth")
d.edge([(1422,485),(1422,562),(1250,562),(1250,603),(1055,603),(1055,628)],"auth","11 CMK",(1250,595))
d.edge([(315,203),(435,203),(435,288),(905,288),(905,204)],"auth","12 AIM",(586,284))
d.edge([(550,188),(624,188)],"config")
d.edge([(624,211),(616,211),(616,260),(440,260),(440,184),(335,184)],"auth","13 OIDC",(527,253))
d.save()

# B: hub-spoke, explicit subnet boundaries and generic prefix lengths.
d=D("B-hub-spoke","Azure Databricks | hub-spoke network topology","Source: Genie diagram B | shared connectivity and separate DEV / PRD spoke VNets","Prefix lengths are illustrative, not actual organization CIDRs. Actual routing and connectivity require validation.")
d.group(35,180,236,575,"On-prem data center","external")
d.node(153,260,"users","Users",size=60,width=210)
d.logical(153,420,200,73,"Enterprise DNS","Conditional forwarder")
d.logical(153,590,200,74,"Private sources","Databases")
d.group(305,145,510,675,"Hub VNet","vnet","vnet")
d.group(325,200,470,125,"GatewaySubnet","subnet")
d.node(560,231,"gateway","ExpressRoute / VPN",size=47,width=360)
d.group(325,350,470,125,"AzureFirewallSubnet /26","subnet")
d.node(560,381,"firewall","Azure Firewall",size=47,width=360)
d.group(325,500,470,130,"DNS resolver subnets /28 each","subnet")
d.node(435,533,"resolver","Private Resolver",size=45,width=195)
d.node(685,533,"dns","Private DNS zones",size=45,width=200)
d.group(325,650,470,140,"Transit PE subnet /27","subnet")
d.node(435,685,"private-endpoint","Front-end PE",size=45,width=185)
d.node(685,685,"private-endpoint","Browser auth PE",size=45,width=185)
d.group(865,145,700,315,"DEV spoke VNet /23","vnet","vnet")
d.group(882,202,215,225,"Host /25","subnet")
d.node(990,263,"vm","Classic nodes","NSG + UDR",size=54,width=200)
d.group(1112,202,215,225,"Container /25","subnet")
d.logical(1219,265,183,83,"Spark runtime","Delegated")
d.group(1342,202,205,225,"PE /26","subnet")
d.node(1444,263,"private-endpoint","Private endpoints","Backend / storage / KV",size=50,width=200)
d.group(865,490,700,330,"PRD spoke VNet /22","vnet","vnet")
d.group(882,547,215,235,"Host /24","subnet")
d.node(990,615,"vm","Classic nodes","NSG + UDR",size=54,width=200)
d.group(1112,547,215,235,"Container /24","subnet")
d.logical(1219,616,183,83,"Spark runtime","Delegated")
d.group(1342,547,205,235,"PE /26","subnet")
d.node(1444,615,"private-endpoint","Private endpoints","Backend / storage","KV / SQL",size=50,width=200)
d.edge([(253,626),(286,626),(286,255),(536,255)],"data","ExpressRoute",(395,244),both=True)
d.edge([(560,298),(560,381)],"data",both=True)
d.edge([(815,300),(865,300)],"config","Peering",(840,284),both=True)
d.edge([(815,650),(865,650)],"config","Peering",(840,635),both=True)
d.edge([(963,290),(837,290),(837,415),(583,415)],"data","DEV UDR",(746,402))
d.edge([(963,642),(842,642),(842,427),(583,427)],"data","PRD UDR",(746,446))
d.edge([(253,457),(297,457),(297,555),(412,555)],"config","Forward zones",(357,544))
d.edge([(458,555),(662,555)],"config")
d.edge([(583,404),(820,404),(820,121),(1180,121)],"data","Allow-listed internet egress",(1040,116))
d.save()

# C: federated identity view; grouped grants and permissions.
d=D("C-identity","Azure Databricks | identity and access model","Source: Genie diagram C | Entra source of truth, account federation, workspace privileges and UC","Group-based authorization and separation of deployment and job identities; original source retained in Mermaid.")
d.group(35,145,355,660,"Microsoft Entra ID","tenant")
d.node(212,205,"groups","Persona groups","Owner, engineer, analyst, support",size=53,width=330)
d.node(121,365,"pim","PIM","JIT membership",size=46,width=140)
d.node(300,365,"groups","Admin groups","Account / metastore / WS",size=46,width=170)
d.node(210,520,"sp","Service principals","Mgmt / deploy / orch / BI",size=54,width=300)
d.logical(212,695,285,65,"Conditional Access","MFA at sign-in")
d.group(425,145,332,660,"Databricks account","vendor")
d.logical(591,218,280,86,"Automatic identity","management (AIM)")
d.logical(591,385,280,70,"Account groups")
d.logical(591,510,280,83,"Account SPs","Entra + Databricks jobs SP")
d.logical(591,690,280,70,"Admin roles","Account / metastore admin")
d.group(792,145,350,660,"Identity-federated workspace","vendor")
d.logical(967,235,300,97,"Entitlements","Workspace + SQL access","No unrestricted cluster creation")
d.logical(967,405,300,97,"Object permissions","Policies, warehouses, jobs","Dashboards")
d.logical(967,625,300,83,"Run-as","Jobs and pipelines use jobs SP")
d.group(1177,145,388,660,"Unity Catalog","vendor")
d.logical(1371,210,338,80,"Workspace bindings","Catalog, credential, location")
d.logical(1371,355,338,100,"Grants","Catalog, schema, table, volume")
d.logical(1371,520,338,75,"Ownership","Groups and SPs only")
d.logical(1371,685,338,82,"Sensitive-data governance","Governed tags, ABAC, filters, masks")
d.edge([(240,231),(451,231)],"config","Sync",(346,219))
d.edge([(144,388),(277,388)],"auth")
d.edge([(323,387),(400,387),(400,260),(451,260)],"config")
d.edge([(237,547),(405,547),(405,289),(451,289)],"config")
d.edge([(591,304),(591,385)],"config")
d.edge([(451,290),(434,290),(434,551),(451,551)],"config")
d.edge([(323,404),(409,404),(409,725),(451,725)],"auth")
d.edge([(731,420),(768,420),(768,282),(817,282)],"auth")
d.edge([(731,435),(817,435)],"auth")
d.edge([(731,548),(768,548),(768,468),(817,468)],"auth")
d.edge([(731,566),(768,566),(768,666),(817,666)],"auth")
d.edge([(731,400),(1158,400),(1158,405),(1202,405)],"auth")
d.edge([(731,570),(1158,570),(1158,557),(1202,557)],"auth")
d.edge([(731,583),(1166,583),(1166,421),(1202,421)],"auth")
d.edge([(1371,290),(1371,355)],"config")
d.edge([(1540,405),(1550,405),(1550,725),(1540,725)],"auth")
d.edge([(212,760),(212,784),(967,784),(967,805)],"auth","CA / MFA at sign-in",(600,777))
d.save()

# D: object model. Do not use invented Azure icons for logical UC objects.
d=D("D-unity-catalog","Azure Databricks | Unity Catalog object hierarchy","Source: Genie diagram D | storage credentials, catalog bindings and governed schemas","External locations and catalog bindings control authorization; Azure icons are used only for real Azure resources.")
d.group(35,125,280,705,"Azure storage resources","rg","resource-group")
d.node(175,215,"mi","Access Connector","Managed identity",size=65,width=250)
d.node(175,500,"storage","ADLS Gen2","data / landing",size=70,width=250)
d.edge([(175,280),(175,500)],"auth","Storage role",(175,389))
d.group(350,125,1215,705,"Unity Catalog — regional metastore","vendor","databricks")
d.logical(953,178,280,70,"Metastore","One per region")
d.logical(590,315,240,70,"Storage credential","Access Connector MI")
d.logical(920,315,235,70,"Sandbox catalog","POC only")
d.logical(1190,315,235,70,"Connections","Synapse / Snowflake / JDBC")
d.logical(1450,315,190,70,"Delta Sharing","Shares / recipients")
d.logical(475,470,220,75,"Data external location","Managed storage")
d.logical(720,470,240,75,"Landing external location","File events")
d.logical(995,470,242,75,"BU / env catalog","Isolated + bound")
d.logical(1290,470,270,75,"Foreign catalogs","Read-only federation")
d.logical(745,610,200,70,"Ingestion schema","i_source")
d.logical(995,610,210,70,"Curated schema","c_domain")
d.logical(1245,610,210,70,"Consumption schema","p_product")
d.logical(745,735,220,65,"External volume","Landing files")
d.logical(1105,735,450,65,"Governed objects","Tables · views · volumes · functions · models")
d.edge([(208,247),(340,247),(340,350),(470,350)],"auth")
d.edge([(953,248),(953,278),(590,278),(590,315)],"config")
d.edge([(953,278),(920,278),(920,315)],"config")
d.edge([(953,278),(1190,278),(1190,315)],"config")
d.edge([(1190,278),(1450,278),(1450,315)],"config")
d.edge([(980,248),(980,263),(1054,263),(1054,420),(995,420),(995,470)],"config")
d.edge([(590,385),(590,426),(475,426),(475,470)],"config")
d.edge([(590,426),(720,426),(720,470)],"config")
d.edge([(475,545),(475,559),(995,559),(995,545)],"auth","MANAGED LOCATION",(713,555))
d.edge([(1190,385),(1190,422),(1290,422),(1290,470)],"config")
d.edge([(995,545),(995,574),(745,574),(745,610)],"config")
d.edge([(995,574),(995,610)],"config")
d.edge([(995,574),(1245,574),(1245,610)],"config")
d.edge([(745,680),(745,735)],"config")
d.edge([(845,645),(864,645),(864,713),(1105,713),(1105,735)],"config")
d.edge([(995,680),(995,713)],"config")
d.edge([(1245,680),(1245,713),(1105,713)],"config")
d.edge([(720,545),(720,596),(617,596),(617,767),(635,767)],"config")
d.edge([(210,535),(330,535),(330,507),(365,507)],"data")
d.save()

# E: release stages and six separately managed Terraform root layers.
d=D("E-deployment","Azure Databricks | deployment pipeline and IaC layers","Source: Genie diagram E and section 3.7 | independent state, identities and approval gates","Protected production identity and manual approval. Diagram is a design, not an executed Terraform deployment.")
d.group(35,145,1530,275,"CI/CD promotion pipeline","logical","devops")
for x,title,detail in [(150,"Pull request","Code review"),(365,"Validate","fmt / tflint / policy"),(580,"Plan","Per changed layer"),(795,"Apply dev","Merge to main"),(1010,"Apply tst","After dev"),(1225,"Manual approval","Change ticket"),(1440,"Apply prd","Protected stage")]:
    d.logical(x,250,190,83,title,detail)
for a,b in zip([245,460,675,890,1105,1320],[270,485,700,915,1130,1345]):d.edge([(a,291),(b,291)],"config")
d.group(35,460,1530,360,"Terraform apply order within each environment","logical")
for x,ico,title,details in [(160,"subscription","00 · Foundation",("RG / Key Vault / keys","Cloud / platform SP")), (415,"vnet","10 · Network",("VNet / NSG / PEs / DNS","Network SP")), (670,"databricks","20 · Workspace",("Workspace / storage / CMK","Platform SP")), (925,"groups","30 · Account",("Metastore / NCC / identity","Account mgmt SP")), (1180,"storage","40 · Unity Catalog",("Catalogs / grants / bindings","Metastore mgmt SP")), (1430,"databricks","50 · WS config",("Policies / warehouses / settings","Workspace admin SP"))]:
    d.node(x,531,ico,title,*details,size=64,width=248)
for a,b in zip([192,447,702,957,1212],[383,638,893,1148,1398]):d.edge([(a,563),(b,563)],"config")
d.edge([(795,333),(795,460)],"config","Apply layer order",(795,442))
d.logical(795,722,465,75,"Separate private remote state per layer","Federated identities; no secrets in code")
d.logical(1365,722,340,75,"Declarative Automation Bundles","Jobs / pipelines / notebooks / dashboards")
d.edge([(1430,670),(1430,722)],"config")
d.save()
if __name__ == "__main__":
    for d in DIAGRAMS:
        subprocess.run(["inkscape",str(OUT/(d.name+".svg")),"--export-type=png","--export-width=2400","--export-filename="+str(OUT/(d.name+".png"))],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
