      *****************************************************************
      * ORDERS: price a CSV of orders against a product table.
      * Each line is customer,product,quantity[,coupon].
      * Quantity discounts, one coupon, and a summary per product.
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ORDERS.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ORDER-FILE ASSIGN TO "orders.csv"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  ORDER-FILE.
       01  ORDER-LINE              PIC X(60).
       WORKING-STORAGE SECTION.
       01  PRODUCT-DATA.
           05  FILLER  PIC X(21) VALUE "BOLT  HEX BOLT  00025".
           05  FILLER  PIC X(21) VALUE "GEAR  GEAR 40T  01250".
           05  FILLER  PIC X(21) VALUE "LAMP  WORK LAMP 03999".
           05  FILLER  PIC X(21) VALUE "VISE  BENCH VISE12999".
       01  PRODUCT-TABLE REDEFINES PRODUCT-DATA.
           05  PRODUCT OCCURS 4 TIMES INDEXED BY PX.
               10  P-CODE          PIC X(6).
               10  P-NAME          PIC X(10).
               10  P-PRICE         PIC 9(3)V99.
       01  SALES-TABLE.
           05  SALES OCCURS 4 TIMES.
               10  S-UNITS         PIC 9(5) VALUE ZERO.
               10  S-VALUE         PIC 9(7)V99 VALUE ZERO.
       01  ORDER-FIELDS.
           05  O-CUSTOMER          PIC X(15).
           05  O-CODE              PIC X(6).
           05  O-QTY-TEXT          PIC X(6).
           05  O-COUPON            PIC X(8).
       77  O-QTY                   PIC 9(4).
       77  FIELD-COUNT             PIC 9.
       77  I                       PIC 9.
       77  DIGITS-SEEN             PIC 99.
       77  LINE-NO                 PIC 9(4) VALUE ZERO.
       77  DISCOUNT-PCT            PIC 99.
       77  AMOUNT                  PIC 9(7)V99.
       77  AMOUNT-ED               PIC Z,ZZZ,ZZ9.99.
       77  UNITS-ED                PIC ZZ,ZZ9.
       77  MESSAGE-LINE            PIC X(50).
       77  MSG-POS                 PIC 99.
       77  END-SWITCH              PIC X VALUE "N".
           88  END-OF-ORDERS       VALUE "Y".
       PROCEDURE DIVISION.
       MAIN-LINE.
           OPEN INPUT ORDER-FILE
           PERFORM UNTIL END-OF-ORDERS
               READ ORDER-FILE
                   AT END SET END-OF-ORDERS TO TRUE
                   NOT AT END PERFORM ONE-ORDER
               END-READ
           END-PERFORM
           CLOSE ORDER-FILE
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 4
               MOVE S-UNITS (I) TO UNITS-ED
               MOVE S-VALUE (I) TO AMOUNT-ED
               DISPLAY P-NAME (I) UNITS-ED " " AMOUNT-ED
           END-PERFORM
           STOP RUN.
       ONE-ORDER.
           ADD 1 TO LINE-NO
           IF ORDER-LINE = SPACES OR ORDER-LINE (1:1) = "#"
               EXIT PARAGRAPH
           END-IF
           MOVE SPACES TO ORDER-FIELDS
           MOVE ZERO TO FIELD-COUNT
           INSPECT ORDER-LINE CONVERTING
               "abcdefghijklmnopqrstuvwxyz" TO
               "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
           UNSTRING ORDER-LINE DELIMITED BY ","
               INTO O-CUSTOMER O-CODE O-QTY-TEXT O-COUPON
               TALLYING IN FIELD-COUNT
           END-UNSTRING
           IF FIELD-COUNT < 3
               MOVE "TOO FEW FIELDS" TO MESSAGE-LINE
               PERFORM REJECT-ORDER
               EXIT PARAGRAPH
           END-IF
           PERFORM CHECK-QUANTITY
           IF O-QTY = ZERO
               MOVE SPACES TO MESSAGE-LINE
               STRING "BAD QUANTITY " DELIMITED BY SIZE
                      O-QTY-TEXT DELIMITED BY SPACE
                      INTO MESSAGE-LINE
               PERFORM REJECT-ORDER
               EXIT PARAGRAPH
           END-IF
           SET PX TO 1
           SEARCH PRODUCT
               AT END
                   MOVE SPACES TO MESSAGE-LINE
                   STRING "NO PRODUCT " DELIMITED BY SIZE
                          O-CODE DELIMITED BY SPACE
                          INTO MESSAGE-LINE
                   PERFORM REJECT-ORDER
               WHEN P-CODE (PX) = O-CODE
                   PERFORM PRICE-ORDER
           END-SEARCH.
       CHECK-QUANTITY.
           MOVE ZERO TO O-QTY DIGITS-SEEN
           INSPECT O-QTY-TEXT TALLYING DIGITS-SEEN
               FOR CHARACTERS BEFORE INITIAL SPACE
           IF DIGITS-SEEN > 0 AND DIGITS-SEEN < 5
               IF O-QTY-TEXT (1:DIGITS-SEEN) IS NUMERIC
                   MOVE O-QTY-TEXT (1:DIGITS-SEEN) TO O-QTY
               END-IF
           END-IF.
       PRICE-ORDER.
           EVALUATE O-QTY
               WHEN 1 THRU 9     MOVE 0  TO DISCOUNT-PCT
               WHEN 10 THRU 99   MOVE 5  TO DISCOUNT-PCT
               WHEN OTHER        MOVE 12 TO DISCOUNT-PCT
           END-EVALUATE
           IF O-COUPON = "TENOFF"
               ADD 10 TO DISCOUNT-PCT
           END-IF
           COMPUTE AMOUNT ROUNDED =
               O-QTY * P-PRICE (PX) * (100 - DISCOUNT-PCT) / 100
           SET I TO PX
           ADD O-QTY TO S-UNITS (I)
               ON SIZE ERROR DISPLAY "UNITS OVERFLOW " P-CODE (PX)
           END-ADD
           ADD AMOUNT TO S-VALUE (I)
           MOVE AMOUNT TO AMOUNT-ED
           MOVE SPACES TO MESSAGE-LINE
           MOVE 1 TO MSG-POS
           STRING O-CUSTOMER DELIMITED BY "  "
                  " / " P-NAME (PX) DELIMITED BY SIZE
                  INTO MESSAGE-LINE WITH POINTER MSG-POS
           END-STRING
           DISPLAY MESSAGE-LINE (1:30) AMOUNT-ED.
       REJECT-ORDER.
           DISPLAY "LINE " LINE-NO ": " MESSAGE-LINE
           MOVE 1 TO RETURN-CODE.
