# TX plan build - how to run (D059, D060)
Windows (factory PC):  E:\CL\.venv\Scripts\python E:\CL\99_Scripts\tx\plan_build\run_all.py v2.5-TEST6
Output: E:\CL\90_Plans\TX_W48_<version>\ (Excel plan, release check, flags). Library = E:\CL (found from the script's own folder; CL_ROOT overrides).
Needs: Python 3.13 + pandas 3.0.5, numpy 2.5.3, openpyxl 3.1.5, shapely 2.2.0, spyrrow 0.10.0, pypdf, ezdxf, pywin32 (Excel) - see requirements.txt.
Office: LibreOffice if installed, else Microsoft Excel through COM (OFFICE=excel forces Excel).
Nesting (D060 Adopted, Beda 02-12): hybrid true shapes (plan\nest_hybrid.py) vs MaxRects per block, fewer sheets wins (NR15 = hybrid).
  Needs Nestbolt 0.2.0 (pinned, NR25) at 97_App\engine\nestbolt\nestbolt.exe (NESTBOLT env overrides; old layout E:\CL\tools\nestbolt still found); another version or a missing
  binary -> rectangles, flagged in Review. Nestbolt --repeatable, NR22 nestbolt_seconds = 30 per call, NR24 seed = 1, NR26 S1 fill 0.85.
  Inside the D039 loop (nest_pre.py) blocks are nested with rectangles only; the hybrid runs once in build_xlsx3 after the loop.
  Parallel workers = all CPU cores (NR19); results cached by content hash in plan\nest_cache (key = block rows + sheet + gap/edge +
  seconds + seed + S1 settings + "hybrid nestbolt <version>"). NR15 = sparrow gives back the D048 engine, maxrects = rectangles only.
