      *****************************************************************
      * DATECHK: check dates typed as YYYYMMDD and name the weekday.
      * Written the way it was done in 1974: GO TO and fall through.
      * A date of all zeros ends the run.
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DATECHK.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  W-DATE.
           05  W-YEAR              PIC 9(4).
           05  W-MONTH             PIC 99.
           05  W-DAY               PIC 99.
       01  W-MONTH-TABLE.
           05  FILLER              PIC X(24)
               VALUE "312831303130313130313031".
       01  FILLER REDEFINES W-MONTH-TABLE.
           05  W-MDAYS             PIC 99 OCCURS 12.
       01  W-NAMES.
           05  FILLER              PIC X(27)
               VALUE "SUNDAY   MONDAY   TUESDAY  ".
           05  FILLER              PIC X(36)
               VALUE "WEDNESDAYTHURSDAY FRIDAY   SATURDAY ".
       01  FILLER REDEFINES W-NAMES.
           05  W-NAME              PIC X(9) OCCURS 7.
       77  W-LEAP                  PIC 9.
       77  W-Q                     PIC 9(6).
       77  W-R                     PIC 9(4).
       77  W-SERIAL                PIC 9(7).
       77  W-Y                     PIC 9(4).
       77  W-DOY                   PIC 999.
       77  W-I                     PIC 99.
       77  W-GOOD                  PIC 9(4) VALUE 0.
       77  W-BAD                   PIC 9(4) VALUE 0.
       PROCEDURE DIVISION.
       NEXT-DATE.
           ACCEPT W-DATE.
           IF W-DATE = "00000000" GO TO FINISH.
           IF W-DATE NOT NUMERIC GO TO NOT-A-DATE.
           IF W-YEAR < 1601 GO TO TOO-EARLY.
           IF W-MONTH < 1 OR W-MONTH > 12 GO TO BAD-MONTH.
           MOVE 0 TO W-LEAP.
           DIVIDE W-YEAR BY 4 GIVING W-Q REMAINDER W-R.
           IF W-R NOT = 0 GO TO LEAP-KNOWN.
           MOVE 1 TO W-LEAP.
           DIVIDE W-YEAR BY 100 GIVING W-Q REMAINDER W-R.
           IF W-R NOT = 0 GO TO LEAP-KNOWN.
           DIVIDE W-YEAR BY 400 GIVING W-Q REMAINDER W-R.
           IF W-R NOT = 0 MOVE 0 TO W-LEAP.
       LEAP-KNOWN.
           IF W-DAY < 1 GO TO BAD-DAY.
           IF W-MONTH = 2 AND W-DAY = 29 AND W-LEAP = 1
               GO TO DAY-OK.
           IF W-DAY > W-MDAYS (W-MONTH) GO TO BAD-DAY.
       DAY-OK.
           MOVE W-DAY TO W-DOY.
           MOVE 1 TO W-I.
       ADD-MONTH.
           IF W-I = W-MONTH GO TO MONTHS-DONE.
           ADD W-MDAYS (W-I) TO W-DOY.
           ADD 1 TO W-I.
           GO TO ADD-MONTH.
       MONTHS-DONE.
           IF W-MONTH > 2 ADD W-LEAP TO W-DOY.
           SUBTRACT 1 FROM W-YEAR GIVING W-Y.
           COMPUTE W-SERIAL = W-Y * 365 + W-DOY.
           DIVIDE W-Y BY 4 GIVING W-Q.
           ADD W-Q TO W-SERIAL.
           DIVIDE W-Y BY 100 GIVING W-Q.
           SUBTRACT W-Q FROM W-SERIAL.
           DIVIDE W-Y BY 400 GIVING W-Q.
           ADD W-Q TO W-SERIAL.
           DIVIDE W-SERIAL BY 7 GIVING W-Q REMAINDER W-R.
           ADD 1 TO W-R.
           ADD 1 TO W-GOOD.
           DISPLAY W-DATE " " W-NAME (W-R) " DAY " W-DOY.
           GO TO NEXT-DATE.
       NOT-A-DATE.
           DISPLAY W-DATE " NOT NUMERIC".
           GO TO COUNT-BAD.
       TOO-EARLY.
           DISPLAY W-DATE " BEFORE 1601".
           GO TO COUNT-BAD.
       BAD-MONTH.
           DISPLAY W-DATE " NO MONTH " W-MONTH.
           GO TO COUNT-BAD.
       BAD-DAY.
           DISPLAY W-DATE " NO DAY " W-DAY.
       COUNT-BAD.
           ADD 1 TO W-BAD.
           GO TO NEXT-DATE.
       FINISH.
           DISPLAY "GOOD " W-GOOD " BAD " W-BAD.
           STOP RUN.
