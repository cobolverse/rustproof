      *****************************************************************
      * LOAN: how a loan is paid off, month by month.
      * Asks for the principal, the yearly rate in percent and the
      * monthly payment. Prints the first year and then each January.
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOAN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  LOAN-TERMS.
           05  PRINCIPAL           PIC 9(6)V99.
           05  YEAR-RATE           PIC 99V999.
           05  PAYMENT             PIC 9(5)V99.
       01  RUNNING.
           05  BALANCE             PIC S9(7)V99.
           05  MONTH-RATE          PIC V9(8).
           05  INTEREST            PIC 9(5)V99.
           05  PRINCIPAL-PART      PIC S9(6)V99.
           05  TOTAL-INTEREST      PIC 9(7)V99.
           05  MONTH-NO            PIC 9(3).
       01  REPORT-LINE.
           05  R-MONTH             PIC ZZ9.
           05  R-PAYMENT           PIC ZZ,ZZ9.99.
           05  R-INTEREST          PIC ZZ,ZZ9.99.
           05  R-BALANCE           PIC Z,ZZZ,ZZ9.99.
       77  YEARS-ED                PIC Z9.
       77  MONTHS-ED               PIC Z9.
       77  YEAR-PART               PIC 99.
       77  MONTH-PART              PIC 99.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "PRINCIPAL?"
           ACCEPT PRINCIPAL
           DISPLAY "YEARLY RATE, PERCENT?"
           ACCEPT YEAR-RATE
           DISPLAY "MONTHLY PAYMENT?"
           ACCEPT PAYMENT
           IF PRINCIPAL = ZERO OR PAYMENT = ZERO
               DISPLAY "NOTHING TO DO"
               MOVE 2 TO RETURN-CODE
               STOP RUN
           END-IF
           MOVE PRINCIPAL TO BALANCE
           MOVE ZERO TO TOTAL-INTEREST MONTH-NO
           COMPUTE MONTH-RATE ROUNDED = YEAR-RATE / 1200
           COMPUTE INTEREST ROUNDED = BALANCE * MONTH-RATE
           IF PAYMENT NOT > INTEREST
               DISPLAY "THE PAYMENT NEVER COVERS THE INTEREST"
               MOVE 1 TO RETURN-CODE
               STOP RUN
           END-IF
           PERFORM PAY-ONE-MONTH
               UNTIL BALANCE = ZERO OR MONTH-NO = 600
           IF BALANCE > ZERO
               DISPLAY "NOT PAID OFF AFTER 50 YEARS"
           ELSE
               DIVIDE MONTH-NO BY 12 GIVING YEAR-PART
                   REMAINDER MONTH-PART
               MOVE YEAR-PART TO YEARS-ED
               MOVE MONTH-PART TO MONTHS-ED
               DISPLAY "PAID OFF IN " YEARS-ED " YEARS "
                   MONTHS-ED " MONTHS"
           END-IF
           MOVE TOTAL-INTEREST TO R-BALANCE
           DISPLAY "INTEREST PAID " R-BALANCE
           STOP RUN.
       PAY-ONE-MONTH.
           ADD 1 TO MONTH-NO
           COMPUTE INTEREST ROUNDED = BALANCE * MONTH-RATE
           ADD INTEREST TO TOTAL-INTEREST
           SUBTRACT INTEREST FROM PAYMENT GIVING PRINCIPAL-PART
           IF PRINCIPAL-PART > BALANCE
               ADD BALANCE INTEREST GIVING PAYMENT
               MOVE ZERO TO BALANCE
           ELSE
               SUBTRACT PRINCIPAL-PART FROM BALANCE
           END-IF
           IF MONTH-NO < 13 OR FUNCTION MOD (MONTH-NO 12) = 1
               OR BALANCE = ZERO
               MOVE MONTH-NO TO R-MONTH
               MOVE PAYMENT TO R-PAYMENT
               MOVE INTEREST TO R-INTEREST
               MOVE BALANCE TO R-BALANCE
               DISPLAY REPORT-LINE
           END-IF.
