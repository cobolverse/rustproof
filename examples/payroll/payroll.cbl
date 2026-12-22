      *****************************************************************
      * PAYROLL: weekly pay register.
      * Reads EMPLOYEE.DAT, prints one line per employee and totals.
      * Overtime is time and a half over 40 hours. Salaried staff are
      * paid 40 hours whatever they worked. Tax is by bracket.
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT EMP-FILE ASSIGN TO "employee.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  EMP-FILE.
       01  EMP-REC.
           05  EMP-ID              PIC 9(5).
           05  EMP-NAME            PIC X(20).
           05  EMP-TYPE            PIC X.
               88  EMP-HOURLY      VALUE "H".
               88  EMP-SALARIED    VALUE "S".
           05  EMP-HOURS           PIC 9(3)V9.
           05  EMP-RATE            PIC 9(3)V99.
       WORKING-STORAGE SECTION.
       01  WS-SWITCHES.
           05  WS-EOF-SW           PIC X VALUE "N".
               88  WS-EOF          VALUE "Y".
       01  WS-CALC.
           05  WS-REG-HOURS        PIC 9(3)V9.
           05  WS-OT-HOURS         PIC 9(3)V9.
           05  WS-GROSS            PIC 9(6)V99.
           05  WS-TAX              PIC 9(6)V99.
           05  WS-NET              PIC 9(6)V99.
       01  WS-TOTALS.
           05  WS-COUNT            PIC 9(4) VALUE ZERO.
           05  WS-BAD-COUNT        PIC 9(4) VALUE ZERO.
           05  WS-TOT-GROSS        PIC 9(8)V99 VALUE ZERO.
           05  WS-TOT-NET          PIC 9(8)V99 VALUE ZERO.
       01  WS-DETAIL.
           05  D-ID                PIC Z(4)9.
           05  FILLER              PIC X VALUE SPACE.
           05  D-NAME              PIC X(20).
           05  D-OT                PIC ZZ9.9.
           05  FILLER              PIC X VALUE SPACE.
           05  D-GROSS             PIC $$$$,$$9.99.
           05  D-TAX               PIC $$$$,$$9.99.
           05  D-NET               PIC $$$$,$$9.99.
       01  WS-TOTAL-LINE.
           05  FILLER              PIC X(10) VALUE "TOTAL".
           05  T-COUNT             PIC ZZZ9.
           05  T-GROSS             PIC $$$,$$$,$$9.99.
           05  T-NET               PIC $$$,$$$,$$9.99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           OPEN INPUT EMP-FILE
           DISPLAY "   ID NAME                   OT      GROSS"
               "        TAX        NET"
           PERFORM READ-EMP
           PERFORM PROCESS-EMP UNTIL WS-EOF
           PERFORM PRINT-TOTALS
           CLOSE EMP-FILE
           IF WS-BAD-COUNT > 0
               MOVE 4 TO RETURN-CODE
           END-IF
           STOP RUN.
       READ-EMP.
           READ EMP-FILE
               AT END SET WS-EOF TO TRUE
           END-READ.
       PROCESS-EMP.
           IF EMP-HOURLY OR EMP-SALARIED
               PERFORM COMPUTE-PAY
               PERFORM PRINT-DETAIL
           ELSE
               DISPLAY "BAD TYPE " EMP-TYPE " FOR " EMP-ID
               ADD 1 TO WS-BAD-COUNT
           END-IF
           PERFORM READ-EMP.
       COMPUTE-PAY.
           MOVE ZERO TO WS-OT-HOURS
           IF EMP-SALARIED
               MOVE 40 TO WS-REG-HOURS
           ELSE
               IF EMP-HOURS > 40
                   MOVE 40 TO WS-REG-HOURS
                   SUBTRACT 40 FROM EMP-HOURS GIVING WS-OT-HOURS
               ELSE
                   MOVE EMP-HOURS TO WS-REG-HOURS
               END-IF
           END-IF
           COMPUTE WS-GROSS ROUNDED =
               WS-REG-HOURS * EMP-RATE + WS-OT-HOURS * EMP-RATE * 1.5
           EVALUATE TRUE
               WHEN WS-GROSS <= 200
                   MOVE ZERO TO WS-TAX
               WHEN WS-GROSS <= 1000
                   COMPUTE WS-TAX ROUNDED = (WS-GROSS - 200) * 0.15
               WHEN OTHER
                   COMPUTE WS-TAX ROUNDED =
                       120 + (WS-GROSS - 1000) * 0.28
           END-EVALUATE
           SUBTRACT WS-TAX FROM WS-GROSS GIVING WS-NET
           ADD 1 TO WS-COUNT
           ADD WS-GROSS TO WS-TOT-GROSS
           ADD WS-NET TO WS-TOT-NET.
       PRINT-DETAIL.
           MOVE EMP-ID TO D-ID
           MOVE EMP-NAME TO D-NAME
           MOVE WS-OT-HOURS TO D-OT
           MOVE WS-GROSS TO D-GROSS
           MOVE WS-TAX TO D-TAX
           MOVE WS-NET TO D-NET
           DISPLAY WS-DETAIL.
       PRINT-TOTALS.
           MOVE WS-COUNT TO T-COUNT
           MOVE WS-TOT-GROSS TO T-GROSS
           MOVE WS-TOT-NET TO T-NET
           DISPLAY WS-TOTAL-LINE.
