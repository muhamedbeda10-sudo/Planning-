# Standard cable box (024) part lists inferred from the standard DXF drawings in E:\Design\...\024 - Cable box
# Each drawing has detail pages: part label + qty ("FRONT COVER 1 Pc.", "WELDING PART 6 Pcs.") and the flat (developed) view.
# (part, thk, material, L, W, qty, machine, confidence, note)
W=('Welding part (bracket)',5,'MS HR',90,50,6,'Bodor laser','High','label 6 Pcs; 5 mm per flat pattern 024-00003D11')
H=('Handle (Ø8 rod)',None,'Rod Ø8',None,None,2,'Saw / manual','High','label 2 Pcs; ERP C-SPR-080 rod')
def S(n,L,Wd,q=1,c='High',t=3,m='MS HR',note='label + flat view'): return (n,t,m,L,Wd,q,'Bodor laser',c,note)
AL='Aluminium'
CBP={
'024-00002D11':[S('Main body',2255.3,387.7),S('Front cover',878.1,828.1),S('Gland plate 1',750,98.9,c='Medium'),S('Gland plate 2',750,77.9,c='Medium'),S('Gland plate 3 (with flange)',750,183.1,c='Medium'),S('Bottom back',690,64),W,H],
'024-00002D15':[S('Main body',1825.3,387.7),S('Front cover',828.1,663.1),S('Gland plate (Aluminium)',750.1,362.2,c='Medium',t=4,m=AL,note='drawing: GLAND PLATE ALUMINIUM 4mm; qty 1 assumed'),S('Bottom back',690,64),W,H],
'024-00003D11':[S('Main body',2195.3,377.7,note='FLAT PATTERN sheet'),S('Front cover',893.1,738.1,note='FLAT PATTERN sheet'),S('Gland plate 1',660,148.9,note='FLAT PATTERN sheet'),S('Gland plate 2 (with flange)',660,203.1,note='FLAT PATTERN sheet'),S('Bottom back',600,64,note='FLAT PATTERN sheet'),W,H],
'024-00003D12':[S('Main body',2195.3,377.7,note='FLAT PATTERN sheet'),S('Front cover',893.1,738.1,note='FLAT PATTERN sheet'),S('Gland plate (Aluminium, undrilled)',660,330,c='Medium',t=4,m=AL,note='size from FLAT PATTERN; Aluminium 4mm per ERP C-ALS-004'),S('Bottom back',600,64,note='FLAT PATTERN sheet'),W,H],
'024-00003D13':[S('Main body',1695.3,377.7,note='FLAT PATTERN sheet'),S('Front cover',738.1,643.1,note='FLAT PATTERN sheet'),S('Gland plate (Aluminium, undrilled)',660,352,t=4,m=AL,note='FLAT PATTERN; drawing ALUMINUM-4MM'),S('Bottom back',600,64,note='FLAT PATTERN sheet'),W,H],
'024-00005D12':[S('Main body',2245.3,497.7,c='Medium',note='label; size from developed view'),S('Front cover',863.1,848.1,c='Medium',note='label; size from developed view'),S('Gland plate (Aluminium)',817.7,490.2,c='Medium',t=4,m=AL,note='drawing: Aluminium-4mm, 3.30 kg'),S('Bottom back',710,64),W,H],
'024-00007D11':[S('Main body',1825.3,327.7),S('Front cover',783.1,588.1,c='Medium'),S('Gland plate 1',510,128.9,c='Medium'),S('Gland plate 2',510,172.9,c='Medium'),S('Bottom back',450,64),W,H],
'024-00007D12':[S('Main body',1825.3,327.7),S('Front cover',783.1,588.1,c='Medium'),S('Gland plate (Aluminium)',558.6,319.3,c='Medium',t=4,m=AL,note='drawing: 4 MM - Aluminum'),S('Bottom back',450,64),W,H],
'024-00007D15':[S('Main body',1930.3,392.7),S('Front cover',783.1,693.1,c='Medium'),S('Gland plate 1',615,188.9,c='Medium'),S('Gland plate 2',615,177.9,c='Medium'),S('Bottom back',555,64),W,H],
'024-00007D14':[S('Main body',2115.3,392.7,note='024-00007D14 -R1 DXF flat view (D15 calibration: all 5 D15 sizes read the same way match this table)'),S('Front cover',823.1,798.1,c='Medium',note='DXF flat view, same method as D15'),S('Gland plate 1',720,183.8,c='Medium',note='DXF flat view, same method as D15'),S('Gland plate 2',720,182.8,c='Medium',note='DXF flat view, same method as D15'),S('Bottom back',660,54,c='Medium',note='DXF flat view; width 54 (other std boxes 64)'),('Welding part (bracket)',5,'MS HR',87,50,6,'Bodor laser','High','label 6 Pcs; 5mm; flat 87x50 on 024-00007D14'),H],
'024-00009D11':[S('Main body',2186,403),S('Front cover',843.1,828.1),S('Gland plate 1',750,260.8,c='Medium'),S('Gland plate 2 (with flange)',750,115.8,c='Medium'),S('Bottom back',690,64),W,H],
'024-00010D15':[S('Main body',1795.3,447.7),S('Front cover',798.1,660.1),S('Gland plate (Aluminium, undrilled)',720,421.8,t=4,m=AL,note='drawing: 4mm Aluminium, 2.87 kg'),S('Bottom back',660,64),W,H],
'024-00023D11':[S('Main body',2346,518),S('Front cover',903,868,c='Medium'),S('Gland plate 1',790,168.9,c='Medium',note='drawing GA says Aluminium 4mm; ERP has no Alu -> MS 3mm per BOM, confirm'),S('Gland plate 2',790,77.9,c='Medium',note='see gland plate 1'),S('Gland plate 3',790,77.9,c='Medium',note='see gland plate 1'),S('Gland plate 4 (with flange)',790,163.1,c='Medium',note='see gland plate 1'),S('Bottom back',730,64),W,H],
}
# 118 LV bushing plate (DXF has a BOM table that the PDF scan missed)
CBP['118-00004D11']=[('Bushing plate',5,'MS HR',203,181,1,'Bodor laser','High','DXF BOM table: Bushing Plate M.S 5x203x181 qty 1; 4 fixing studs M10x60 not cut')]
