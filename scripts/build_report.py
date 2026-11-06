"""Generate the final rubric-mapped report from verified project facts and evidence."""
from pathlib import Path
from datetime import datetime, timezone
from xml.sax.saxutils import escape
import json
import sys
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from analysis import clean_dataset,summarize
OUT=ROOT/'output/pdf';OUT.mkdir(parents=True,exist_ok=True)
PDF=OUT/'Cloud_Dashboard_Phase2_Report.pdf'
state=json.loads((ROOT/'docs/deployment.json').read_text())
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
c=canvas.Canvas(str(PDF),pagesize=A4)
c.setTitle('Project Phase 2 Cloud Dashboard Development')
c.setAuthor('Mbama Chidera and Abel Fekadu')
blue=HexColor('#245fa7');ink=HexColor('#1f2937');gray=HexColor('#64748b');line=HexColor('#dbe0e7')
body=ParagraphStyle('body',fontName='Helvetica',fontSize=10,leading=14,textColor=ink)
small=ParagraphStyle('small',parent=body,fontSize=8.5,leading=11)
page=0

def start(title,wide=False):
    global W,H,y,page
    page+=1;W,H=landscape(A4) if wide else A4;c.setPageSize((W,H))
    c.setFillColor(blue);c.setFont('Helvetica-Bold',15);c.drawString(36,H-40,title)
    c.setStrokeColor(line);c.line(36,H-53,W-36,H-53)
    c.setFillColor(gray);c.setFont('Helvetica',7.5)
    c.drawString(36,22,'Prepared '+stamp);c.drawRightString(W-36,22,f'Page {page}')
    y=H-78

def para(text,compact=False,gap=9):
    global y
    p=Paragraph(text,small if compact else body);_,h=p.wrap(W-72,H)
    if y-h<48:raise RuntimeError(f'Page {page} overflow: {text[:60]}')
    p.drawOn(c,36,y-h);y-=h+gap

def heading(text):
    global y
    y-=4;c.setFillColor(ink);c.setFont('Helvetica-Bold',11.5);c.drawString(36,y,text);y-=20

def table(rows,widths,font=9):
    global y
    data=[[Paragraph(escape(str(cell)),ParagraphStyle('cell',parent=body,fontSize=font,leading=font+3)) for cell in row] for row in rows]
    t=Table(data,colWidths=widths)
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),HexColor('#eaf0f8')),('ROWBACKGROUNDS',(0,1),(-1,-1),[white,HexColor('#f7f8fa')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,0),.5,line)]))
    _,h=t.wrap(W-72,H)
    if y-h<48:raise RuntimeError(f'Table overflow page {page}')
    t.drawOn(c,36,y-h);y-=h+15

def link(label,url):
    return f'<b>{escape(label)}:</b> <link href="{escape(url)}" color="#245fa7">{escape(url)}</link>'

start('Project Phase 2 Cloud Dashboard Development')
para('<b>Course:</b> CPSY 300 Cloud Computing<br/><b>Team:</b> Mbama Chidera and Abel Fekadu<br/><b>Project:</b> Cloud-Native Nutritional Insights Application')
heading('Project outcome')
para('The Phase 1 recipe analysis now runs as an HTTP-triggered Python Azure Function. It reads All_Diets.csv from private Azure Blob Storage and returns calculated results to a publicly accessible Azure Static Web Apps dashboard. The dashboard provides four visualizations, diet and recipe/cuisine filters, refresh, paginated recipes and function-execution metadata.')
heading('Deployment and repository links')
para(link('Dashboard',state['dashboard_url']),True)
para(link('Azure Function',state['function_url']+'/api/insights'),True)
para(link('Health endpoint',state['function_url']+'/api/health'),True)
para(link('GitHub repository',state['repository']),True)
para(link('Successful dashboard deployment',state['repository']+'/actions/runs/42146812112'),True)
para('The repository contains both frontend and backend code. It is currently private; the instructor needs repository access for marking.',True)
heading('Evidence mapped to the rubric')
table([['Rubric category','Marks','Evidence'],['Azure cloud deployment','20','Screenshots 4 and 6'],['Frontend dashboard','20','Screenshots 1 and 3'],['Data visualization','20','Screenshot 2'],['Frontend and function integration','20','Screenshots 7 and 8'],['Cloud practices','10','Screenshots 4 and 5; configuration explained on page 3'],['Documentation and presentation','10','Architecture and explanations on pages 2-4; repository in Screenshot 9; team video submitted separately']],[165,45,313])
c.showPage()

start('Architecture and data workflow')
para('The browser and Azure Function are deployed separately. The frontend requests calculated data from the public HTTP endpoint; the function reads the private dataset using its Azure managed identity.')
# Simple vector architecture diagram, embedded directly in the report.
top=y;box_w=155;box_h=48;x=205
for i,(title,detail) in enumerate([('Browser dashboard','Azure Static Web Apps - Free'),('HTTP analysis function','Azure Functions - Python 3.12'),('Private CSV dataset','Azure Blob Storage - datasets')]):
    by=top-i*80-box_h
    c.setFillColor(HexColor('#eef3f9'));c.setStrokeColor(line);c.roundRect(x,by,box_w,box_h,4,fill=1,stroke=1)
    c.setFillColor(ink);c.setFont('Helvetica-Bold',10);c.drawCentredString(x+box_w/2,by+29,title)
    c.setFillColor(gray);c.setFont('Helvetica',8);c.drawCentredString(x+box_w/2,by+14,detail)
    if i<2:
        c.setStrokeColor(blue);c.line(x+box_w/2,by-3,x+box_w/2,by-29)
        c.line(x+box_w/2,by-29,x+box_w/2-3,by-23);c.line(x+box_w/2,by-29,x+box_w/2+3,by-23)
        c.setFillColor(gray);c.setFont('Helvetica',8);c.drawString(x+box_w+10,by-16,'HTTPS / JSON' if i==0 else 'Managed identity / Blob SDK')
y=top-230
heading('Request and response flow')
para('1. A user selects a diet, enters a recipe/cuisine search, refreshes results or changes recipe pages.<br/>2. JavaScript calls /api/insights with the selected query parameters.<br/>3. Python downloads the actual CSV from the datasets container and validates required columns.<br/>4. Diet and cuisine labels are normalized. Invalid nutrient values are replaced with full-dataset column means before filters are applied.<br/>5. The function calculates diet averages, recipe distribution and each diet\'s top-five protein recipes, then returns chart data, recipes, pagination and metadata.<br/>6. The browser draws the four charts and updates the table from that response.')
heading('Azure resources')
table([['Resource','Deployed configuration'],['Resource group','diet-analysis-phase2-rg'],['Function App','diet-insights-phase2-8567601d; Flex Consumption; 512 MB; Python 3.12; Canada Central'],['Storage Account','dietp28567601d; StorageV2; Standard LRS; Canada Central'],['Dataset','Private datasets container; All_Diets.csv; 703,100 bytes'],['Static Web App','diet-dashboard-phase2-8567601d; Free plan; Central US']],[118,405],8.5)
c.showPage()

start('Dashboard functionality and cloud practices')
heading('Four meaningful visualizations')
table([['Visualization','Meaning'],['Bar chart','Average protein, carbohydrates and fat for each matching diet, in grams per complete recipe.'],['Pie chart','The proportion of matching recipes in each diet.'],['Heatmap','Average nutrient amounts by diet. Darker cells indicate larger values; this is not a correlation matrix.'],['Scatter plot','Protein against carbohydrates for the top five protein-rich recipes per diet; point tooltips identify recipe and cuisine.']],[115,408])
heading('Interaction and metadata')
para('The five diet choices are DASH, keto, Mediterranean, paleo and vegan, with an All diet types option. Recipe/cuisine search and diet selection apply to every chart and the recipe table. Get insights and Refresh request updated results. Previous and Next navigate recipe pages. Loading, empty-result and failed-request states are handled explicitly; a failed refresh labels any retained results as previous data.')
para('Metadata shows the actual function execution time, source blob, downloaded bytes and response generation time. The filtered screenshot shows 1,512 Keto recipes and one diet. The API metadata screenshot records 401.4 ms and a 703,100-byte download. Execution time varies between requests; these are observed examples, not a fixed performance guarantee.',True)
heading('Storage access and environment configuration')
para('The dataset container is private. Blob anonymous access is disabled at account level, secure transfer is required and minimum TLS is 1.2. Public network connectivity permits authenticated storage requests; it does not make the CSV anonymous.')
para('The Function App has a system-assigned managed identity with Storage Blob Data Reader scoped to the datasets container. DATA_STORAGE_ACCOUNT_URL, DATA_CONTAINER and DATA_BLOB are server-side settings. AzureWebJobsStorage configures the function host. No real storage key or connection string is embedded in browser code. The browser config contains only the public function base URL.')
para('CORS allows the deployed dashboard origin. The analysis endpoint is intentionally anonymous and read-only for the public class dashboard; it has no upload or delete operations. Git ignores local settings, credentials and tool folders. The dashboard deployment token is stored as an encrypted GitHub Actions secret.',True)
heading('Scope of the local preview')
para('The local development server uses the same calculation layer and is labeled local. Screenshots in this report show actual Azure services and the deployed dashboard; local preview results are not used as cloud deployment evidence.',True)
c.showPage()

start('Validation challenges and team work division')
heading('Verification results')
para('Eight automated tests passed for dataset averages, diet counts, filters, pagination bounds, empty results, imputation, invalid input, HTTP responses and sanitized storage failures. The initial HTTP unit test used a mocked Blob download; separate real-cloud verification confirmed the actual private Blob download and correct results.')
para('Cloud verification confirmed 7,806 recipes, 1,512 Keto recipes, five diet summaries, 25 top-protein chart points across all diets, the exact dataset byte count, filtered pagination, empty results and the allowed dashboard CORS origin. The deployed website passed browser checks for all four charts, filtering, pagination, refresh, error recovery and mobile horizontal overflow.')
heading('Dataset baseline')
rows,imputed=clean_dataset((ROOT/'phase1/All_Diets.csv').read_bytes())
result=summarize(rows,imputed)
table([['Diet','Recipes','Protein g','Carbs g','Fat g']]+[[r['diet'],r['count'],f"{r['protein']:.2f}",f"{r['carbs']:.2f}",f"{r['fat']:.2f}"] for r in result['charts']['averages']],[125,70,108,110,110],8.5)
para('Nutrients describe complete recipes. Serving sizes are absent. The actual dataset had no invalid or missing macronutrients requiring imputation.',True)
heading('Challenges and resolutions')
para('The earlier manually invoked script required a real HTTP Azure Function wrapper. The supplied HTML had inactive chart and filter placeholders, so chart rendering and requests were implemented. Azure for Students limited resource regions, and Microsoft.Web/Microsoft.App provider registration was required before provisioning. Canada Central and Central US satisfied the subscription policy. Cloud links were tested after deployment rather than inferred from local success.',True)
heading('Team responsibility allocation')
para('<b>Mbama Chidera:</b> Azure Function, Blob Storage, calculation logic, backend configuration and verification.<br/><b>Abel Fekadu:</b> dashboard layout, chart rendering, interaction controls, frontend integration and hosting.<br/><b>Both:</b> integration review, documentation and presentation of their respective parts. This is the team\'s responsibility allocation; work hours, meetings and separate commit authorship are not inferred from it.',True)
para('<b>Presentation and cost:</b> Submit a team video of about 10 minutes showing each member explaining their part and demonstrating working links. No video file has been supplied for this package. Keep the Azure deployments available for recording; delete only the dedicated project resource group after recording and explicit approval. Consumption hosting, LRS storage and Free static hosting limit idle cost but do not guarantee a zero bill.',True)
c.showPage()

evidence=[
('01-dashboard-overview.png','Dashboard overview','Frontend dashboard','8:27 PM','The public dashboard shows Azure connected, 7,806 recipes, five diets, controls and execution metadata.'),
('02-four-visualizations.png','Four data visualizations','Data visualization','8:31 PM','Complete bar chart, pie chart, heatmap and scatter plot generated from the function response.'),
('03-keto-filter.png','Keto filter applied','Frontend interaction','8:36 PM','Keto selection updates matching recipes to 1,512, diets shown to one and the chart results.'),
('04-azure-resource-group.png','Deployed Azure resources','Azure cloud deployment','8:40 PM','The dedicated resource group contains the hosting plan, Static Web App, Function App and Storage Account.'),
('05-storage-security-settings.png','Azure storage configuration','Cloud practices','8:44 PM','StorageV2/LRS configuration, disabled Blob anonymous access, secure transfer and TLS 1.2.'),
('06-blob-dataset-upload.png','Dataset in Azure Blob Storage','Azure cloud deployment','8:51 PM','All_Diets.csv is present in datasets as a 686.62 KiB block blob. The portal access-key label describes this browsing session; the function uses managed identity.'),
('07-function-results.png','Live function calculation results','Frontend and function integration','9:00 PM','The Azure Function URL returns 7,806 total recipes, 1,512 Keto matches and the calculated macronutrient averages.'),
('08-function-metadata.png','Function execution and Blob source','Frontend and function integration','9:01 PM','The response records 401.4 ms, Azure Blob Storage, All_Diets.csv, 703,100 downloaded bytes and a request ID.'),
('09-github-repository.png','Frontend backend and workflow repository','Documentation and source code','9:05 PM','Repository URL, frontend/backend folders, documentation, tests, workflow folder and successful latest checks are visible.')]
for number,(filename,title,category,capture,caption) in enumerate(evidence,1):
    start(f'Screenshot {number}  {title}',True)
    para(f'<b>Rubric:</b> {category} &nbsp; | &nbsp; <b>Taskbar:</b> November 5, 2026, {capture} (computer local time)',True,gap=5)
    para(caption,True,gap=7)
    image=ImageReader(str(ROOT/'evidence'/filename));iw,ih=image.getSize()
    available_h=y-48
    scale=min((W-72)/iw,available_h/ih)
    dw,dh=iw*scale,ih*scale
    c.drawImage(image,(W-dw)/2,48+(available_h-dh)/2,dw,dh,mask='auto')
    c.showPage()
c.save()
reader=PdfReader(str(PDF))
assert len(reader.pages)==13
assert sum(len(p.images) for p in reader.pages)==9
assert len([a for p in reader.pages for a in p.get('/Annots',[])])>=5
print(f'Created {PDF}; 13 pages, 9 screenshots, clickable project links.')
