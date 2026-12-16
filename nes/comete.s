; Comete — original NROM-128 game. Left/right to catch falling crystals.
.segment "HEADER"
.byte "NES",$1a,1,1
.res 10,0
.segment "CODE"
reset:
 sei
 cld
 ldx #$ff
 txs
 inx
 stx $2000
 stx $2001
 stx $4010
 bit $2002
 jsr wait
 jsr wait
 lda #$20
 sta $2006
 stx $2006
 lda #0
 ldy #4
clear:
 sta $2007
 inx
 bne clear
 dey
 bne clear
 lda #$3f
 sta $2006
 stx $2006
colors:
 lda palette,x
 sta $2007
 inx
 cpx #32
 bne colors
 lda #$ff
 ldx #0
hide:
 sta $0200,x
 inx
 bne hide
 ldx #0
init:
 lda sprites,x
 sta $0200,x
 inx
 cpx #24
 bne init
 ldx #0
stars:
 txa
 asl
 asl
 asl
 adc #16
 sta $0218,x
 lda #4
 sta $0219,x
 lda #0
 sta $021a,x
 txa
 asl
 asl
 asl
 asl
 clc
 adc $0218,x
 sta $021b,x
 inx
 inx
 inx
 inx
 cpx #28
 bne stars
 lda #37
 sta $00
loop:
 jsr wait
 lda #0
 sta $2003
 lda #2
 sta $4014
 lda #0
 sta $2005
 sta $2005
 lda #$14
 sta $2001
 lda #1
 sta $4016
 lda #0
 sta $4016
 ldx #6
skip:
 lda $4016
 dex
 bne skip
 lda $4016
 and #1
 beq right
 lda $0203
 cmp #6
 bcc right
 sbc #3
 sta $0203
right:
 lda $4016
 and #1
 beq move
 lda $0203
 cmp #230
 bcs move
 adc #3
 sta $0203
move:
 lda $0203
 clc
 adc #8
 sta $0207
 inc $0208
 inc $0208
 lda $0208
 cmp #196
 bcc loop
 lda $020b
 sec
 sbc $0203
 clc
 adc #6
 cmp #21
 bcs miss
 inc $020d
 lda $020d
 cmp #15
 bcc next
 lda #5
 sta $020d
 inc $0211
 lda $0211
 cmp #15
 bcc next
 lda #5
 sta $0211
 jmp next
miss:
 lda #5
 sta $020d
 sta $0211
next:
 lda #30
 sta $0208
 lda $00
 asl
 asl
 sec
 adc $00
 adc #40
 sta $00
 and #$df
 clc
 adc #12
 sta $020b
 jmp loop
wait:
 bit $2002
 bpl wait
 rts
palette:
.repeat 4
 .byte $01,$2c,$30,$16
.endrepeat
.byte $01,$2c,$30,$12,$01,$28,$30,$16,$01,$30,$2c,$16,$01,$30,$30,$30
sprites:
.byte 202,1,0,120,202,1,$40,128,30,2,1,124,16,5,2,132,16,5,2,122,16,3,1,110
.segment "VECTORS"
.word reset,reset,reset
.segment "CHARS"
.res 16,0
.byte $01,$03,$07,$0f,$3f,$ff,$fc,$08,$00,$00,$01,$03,$06,$18,$03,$08
.byte $18,$3c,$7e,$ff,$ff,$7e,$3c,$18,$00,$08,$10,$20,$00,$00,$00,$00
.byte 0,$66,$ff,$ff,$7e,$3c,$18,0,0,$66,$ff,$ff,$7e,$3c,$18,0
.byte 0,0,0,8,0,0,0,0
.res 8,0
.macro digit aa,b,c,d,e
 .byte 0,aa*16,b*16,c*16,d*16,e*16,0,0
 .res 8,0
.endmacro
digit 7,5,5,5,7
digit 2,6,2,2,7
digit 7,1,7,4,7
digit 7,1,7,1,7
digit 5,5,7,1,1
digit 7,4,7,1,7
digit 7,4,7,5,7
digit 7,1,1,1,1
digit 7,5,7,5,7
digit 7,5,7,1,7
