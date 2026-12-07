Attribute VB_Name = "SCM_Weekly_Report"
Option Explicit

' ============================================================================
'  SCM_Weekly_Report  -  automation for SCM_Inventory_Supplier_Analytics
'
'  Install (one time):
'    1. Open SCM_Inventory_Supplier_Analytics.xlsx in Excel and press Alt+F11.
'    2. In the VBA editor: File > Import File... > choose this .bas file.
'    3. Close the editor. File > Save As > "Excel Macro-Enabled Workbook (*.xlsm)".
'    4. Alt+F8 > RunWeeklyReport > Run.
'
'  The macros use NAMED RANGES (Formulas > Name Manager), not cell addresses,
'  so they keep working if rows or columns move.
'    LastRefreshed, KPI_OTIF, KPI_FillRate, KPI_LostSales, KPI_SupplierOnTime,
'    KPI_Turnover, KPI_DIO, KPI_StockoutA, RP_Action, RP_Reorder_Total,
'    RP_SS_Total, Fix_Suppliers, Yr
' ============================================================================


' ---------------------------------------------------------------------------
'  Main macro: run every step of the weekly report in order
' ---------------------------------------------------------------------------
Public Sub RunWeeklyReport()
    Dim startTime As Double
    Dim reorderRows As Long
    Dim pdfPath As String

    startTime = Timer
    On Error GoTo Fail
    Application.ScreenUpdating = False

    RefreshAndStamp                          ' 1. recalculate + time stamp
    reorderRows = HighlightReorderRows()     ' 2. colour rows that need a PO
    LogKPIs                                  ' 3. add this week's KPIs to KPI_History
    pdfPath = ExportDashboardPDF()           ' 4. save the dashboard as PDF

    Application.ScreenUpdating = True
    ThisWorkbook.Worksheets("Dashboard").Activate
    MsgBox "Weekly report finished in " & Format(Timer - startTime, "0.0") & " seconds." & vbCrLf & vbCrLf & _
           "OTIF: " & Format(NamedValue("KPI_OTIF"), "0.0%") & vbCrLf & _
           "Rows that need a purchase order: " & reorderRows & vbCrLf & _
           "PDF saved to: " & pdfPath, vbInformation, "Supply chain weekly report"
    Exit Sub

Fail:
    Application.ScreenUpdating = True
    MsgBox "The report stopped: " & Err.Description, vbExclamation, "Supply chain weekly report"
End Sub


' ---------------------------------------------------------------------------
'  Step 1: recalculate every formula and write the refresh time on the Dashboard
' ---------------------------------------------------------------------------
Public Sub RefreshAndStamp()
    Application.CalculateFull
    With ThisWorkbook.Names("LastRefreshed").RefersToRange
        .Value = Now
        .NumberFormat = "dd-mmm-yyyy hh:mm"
        .HorizontalAlignment = xlLeft
    End With
End Sub


' ---------------------------------------------------------------------------
'  Step 2: highlight SKU x warehouse rows whose December stock is at or below
'  the new reorder point (Action column = "REORDER"). Returns how many.
' ---------------------------------------------------------------------------
Public Function HighlightReorderRows() As Long
    Dim actions As Range
    Dim cell As Range
    Dim ws As Worksheet
    Dim firstRow As Long, lastRow As Long
    Dim flagged As Long

    Set actions = ThisWorkbook.Names("RP_Action").RefersToRange
    Set ws = actions.Worksheet
    firstRow = actions.Row
    lastRow = actions.Row + actions.Rows.count - 1

    ' clear last week's highlight on columns A:C (SKU, product, warehouse)
    ws.Range(ws.Cells(firstRow, 1), ws.Cells(lastRow, 3)).Interior.Pattern = xlNone

    For Each cell In actions.Cells
        If cell.Value = "REORDER" Then
            ws.Range(ws.Cells(cell.Row, 1), ws.Cells(cell.Row, 3)).Interior.Color = RGB(248, 203, 173)
            flagged = flagged + 1
        End If
    Next cell

    HighlightReorderRows = flagged
End Function

' Same as step 2, but can be run on its own from Alt+F8
Public Sub HighlightReorderItems()
    Dim n As Long
    n = HighlightReorderRows()
    MsgBox n & " SKU x warehouse rows are at or below their reorder point.", vbInformation, "Reorder check"
End Sub


' ---------------------------------------------------------------------------
'  Step 3: append the headline KPIs to the KPI_History sheet (created if missing)
'  This builds a week-by-week trend - the "Control" step of DMAIC.
' ---------------------------------------------------------------------------
Public Sub LogKPIs()
    Dim ws As Worksheet
    Dim r As Long

    On Error Resume Next
    Set ws = ThisWorkbook.Worksheets("KPI_History")
    On Error GoTo 0

    If ws Is Nothing Then
        Set ws = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.count))
        ws.Name = "KPI_History"
        ws.Range("A1:J1").Value = Array("Run time", "Analysis year", "OTIF %", "Fill rate %", "Lost sales (INR)", _
                                        "Supplier on-time %", "Inventory turnover (x)", "Days inventory outstanding", _
                                        "Stock-out days (A items)", "Rows to reorder")
        With ws.Range("A1:J1")
            .Font.Bold = True
            .Font.Color = RGB(255, 255, 255)
            .Interior.Color = RGB(31, 58, 95)
            .WrapText = True
        End With
    End If

    r = ws.Cells(ws.Rows.count, 1).End(xlUp).Row + 1
    ws.Cells(r, 1).Value = Now
    ws.Cells(r, 2).Value = NamedValue("Yr")
    ws.Cells(r, 3).Value = NamedValue("KPI_OTIF")
    ws.Cells(r, 4).Value = NamedValue("KPI_FillRate")
    ws.Cells(r, 5).Value = NamedValue("KPI_LostSales")
    ws.Cells(r, 6).Value = NamedValue("KPI_SupplierOnTime")
    ws.Cells(r, 7).Value = NamedValue("KPI_Turnover")
    ws.Cells(r, 8).Value = NamedValue("KPI_DIO")
    ws.Cells(r, 9).Value = NamedValue("KPI_StockoutA")
    ws.Cells(r, 10).Value = NamedValue("RP_Reorder_Total")

    ws.Cells(r, 1).NumberFormat = "dd-mmm-yyyy hh:mm"
    ws.Range(ws.Cells(r, 3), ws.Cells(r, 4)).NumberFormat = "0.0%"
    ws.Cells(r, 5).NumberFormat = "#,##0"
    ws.Cells(r, 6).NumberFormat = "0.0%"
    ws.Cells(r, 7).NumberFormat = "0.0"
    ws.Cells(r, 8).NumberFormat = "0"
    ws.Columns("A:J").ColumnWidth = 16
End Sub


' ---------------------------------------------------------------------------
'  Step 4: export the Dashboard sheet to PDF next to the workbook
'  (or to the TEMP folder if the workbook has not been saved yet)
' ---------------------------------------------------------------------------
Public Function ExportDashboardPDF() As String
    Dim folder As String
    Dim pdfFile As String

    folder = ThisWorkbook.Path
    If folder = "" Then folder = Environ("TEMP")
    pdfFile = folder & Application.PathSeparator & "SCM_Dashboard_" & Format(Now, "yyyy-mm-dd") & ".pdf"

    ThisWorkbook.Worksheets("Dashboard").ExportAsFixedFormat _
        Type:=xlTypePDF, Filename:=pdfFile, Quality:=xlQualityStandard, _
        IncludeDocProperties:=True, IgnorePrintAreas:=False, OpenAfterPublish:=False

    ExportDashboardPDF = pdfFile
End Function


' ---------------------------------------------------------------------------
'  What-if: how much safety stock could we release if the two "Action plan"
'  suppliers delivered to their contracted lead time (SD of 1 day)?
'  Flips the Fix_Suppliers lever, reads total safety stock, then restores it.
' ---------------------------------------------------------------------------
Public Sub CompareSupplierFixScenario()
    Dim lever As Range
    Dim original As Variant
    Dim ssToday As Double, ssFixed As Double

    Set lever = ThisWorkbook.Names("Fix_Suppliers").RefersToRange
    original = lever.Value

    lever.Value = "No"
    Application.Calculate
    ssToday = NamedValue("RP_SS_Total")

    lever.Value = "Yes"
    Application.Calculate
    ssFixed = NamedValue("RP_SS_Total")

    lever.Value = original
    Application.Calculate

    MsgBox "Safety stock value with today's supplier performance: INR " & Format(ssToday, "#,##0") & vbCrLf & _
           "Safety stock value if Action-plan suppliers meet contract: INR " & Format(ssFixed, "#,##0") & vbCrLf & _
           "Stock that a supplier fix releases: INR " & Format(ssToday - ssFixed, "#,##0"), _
           vbInformation, "Supplier fix scenario"
End Sub


' ---------------------------------------------------------------------------
'  Helper: value of a single-cell named range
' ---------------------------------------------------------------------------
Private Function NamedValue(rangeName As String) As Variant
    NamedValue = ThisWorkbook.Names(rangeName).RefersToRange.Value
End Function
