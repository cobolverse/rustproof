      *****************************************************************
      * LEDGER: account statement with a control break per account.
      * TRANS.DAT is in account order. Withdrawals are negative, the
      * sign overpunched in the last digit. Overdrawn accounts pay a
      * fee of 1.5 percent of the overdraft, at least 2.50, and are
      * listed in OVERDRAWN.TXT.
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. LEDGER.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT TRANS-FILE ASSIGN TO "trans.dat"
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-TRANS-STATUS.
           SELECT OVER-FILE ASSIGN TO "overdrawn.txt"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  TRANS-FILE.
       01  TRANS-REC.
           05  TR-ACCOUNT          PIC X(6).
           05  TR-KIND             PIC X.
               88  TR-MONEY        VALUES "D" "W" "I".
               88  TR-NOTE         VALUE "N".
           05  TR-AMOUNT           PIC S9(5)V99.
           05  TR-MEMO             PIC X(12).
       FD  OVER-FILE.
       01  OVER-REC.
           05  OV-ACCOUNT          PIC X(6).
           05  FILLER              PIC X.
           05  OV-BALANCE          PIC -(6)9.99.
           05  FILLER              PIC X.
           05  OV-FEE              PIC ZZ9.99.
       WORKING-STORAGE SECTION.
       77  WS-TRANS-STATUS         PIC XX.
       77  WS-DONE                 PIC X VALUE "N".
       77  WS-ACCOUNT              PIC X(6).
       77  WS-BALANCE              PIC S9(6)V99 COMP-3.
       77  WS-FEE                  PIC 9(3)V99 COMP-3.
       77  WS-LINES                PIC 9(3) COMP.
       77  WS-ACCOUNTS             PIC 9(4) COMP VALUE ZERO.
       77  WS-REJECTS              PIC 9(4) COMP VALUE ZERO.
       77  WS-GRAND                PIC S9(8)V99 COMP-3 VALUE ZERO.
       01  WS-PRINT.
           05  PR-ACCOUNT          PIC X(6).
           05  FILLER              PIC X VALUE SPACE.
           05  PR-MEMO             PIC X(12).
           05  PR-AMOUNT           PIC ZZZ,ZZ9.99-.
           05  PR-BALANCE          PIC ZZZ,ZZ9.99CR.
       PROCEDURE DIVISION.
       000-MAIN.
           OPEN INPUT TRANS-FILE.
           IF WS-TRANS-STATUS NOT = "00"
               DISPLAY "NO TRANSACTIONS, STATUS " WS-TRANS-STATUS
               MOVE 8 TO RETURN-CODE
               STOP RUN.
           OPEN OUTPUT OVER-FILE.
           PERFORM 900-READ.
           PERFORM 100-ACCOUNT THRU 100-EXIT UNTIL WS-DONE = "Y".
           DISPLAY "ACCOUNTS " WS-ACCOUNTS " REJECTS " WS-REJECTS.
           MOVE WS-GRAND TO PR-BALANCE.
           DISPLAY "GRAND TOTAL " PR-BALANCE.
           CLOSE TRANS-FILE OVER-FILE.
           STOP RUN.
       100-ACCOUNT.
           MOVE TR-ACCOUNT TO WS-ACCOUNT.
           MOVE ZERO TO WS-BALANCE WS-LINES.
           PERFORM 200-TRANSACTION THRU 200-EXIT
               UNTIL WS-DONE = "Y" OR TR-ACCOUNT NOT = WS-ACCOUNT.
           IF WS-LINES = ZERO GO TO 100-EXIT.
           ADD 1 TO WS-ACCOUNTS.
           IF WS-BALANCE < ZERO PERFORM 300-OVERDRAWN.
           ADD WS-BALANCE TO WS-GRAND.
       100-EXIT.
           EXIT.
       200-TRANSACTION.
           IF TR-NOTE
               DISPLAY WS-ACCOUNT " NOTE " TR-MEMO
               GO TO 200-NEXT.
           IF NOT TR-MONEY
               ADD 1 TO WS-REJECTS
               GO TO 200-NEXT.
           ADD TR-AMOUNT TO WS-BALANCE
               ON SIZE ERROR
                   DISPLAY WS-ACCOUNT " BALANCE TOO LARGE"
                   ADD 1 TO WS-REJECTS
                   GO TO 200-NEXT.
           ADD 1 TO WS-LINES.
           IF WS-LINES = 1
               MOVE WS-ACCOUNT TO PR-ACCOUNT
           ELSE
               MOVE SPACES TO PR-ACCOUNT.
           MOVE TR-MEMO TO PR-MEMO.
           MOVE TR-AMOUNT TO PR-AMOUNT.
           MOVE WS-BALANCE TO PR-BALANCE.
           DISPLAY WS-PRINT.
       200-NEXT.
           PERFORM 900-READ.
       200-EXIT.
           EXIT.
       300-OVERDRAWN.
           COMPUTE WS-FEE ROUNDED = WS-BALANCE * -0.015
               ON SIZE ERROR MOVE 999.99 TO WS-FEE.
           IF WS-FEE < 2.50 MOVE 2.50 TO WS-FEE.
           MOVE SPACES TO OVER-REC.
           MOVE WS-ACCOUNT TO OV-ACCOUNT.
           MOVE WS-BALANCE TO OV-BALANCE.
           MOVE WS-FEE TO OV-FEE.
           WRITE OVER-REC.
           SUBTRACT WS-FEE FROM WS-BALANCE.
           DISPLAY WS-ACCOUNT " OVERDRAWN, FEE " OV-FEE.
       900-READ.
           READ TRANS-FILE AT END MOVE "Y" TO WS-DONE.
