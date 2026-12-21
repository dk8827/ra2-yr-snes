; 4 MiB BG1 cache. The map stores fixed VRAM character IDs. Two blocks
; sharing a dynamic slot can never appear together, including subpixel pans.
; $7F:2000..4FFF holds one position tag per VRAM word offset (sparse).
; $7F:5000 holds a stack of up to 180 two-byte directory offsets.
.segment "LAND0"
.export landDirectory, landExtra, landFirst, landSecond
landDirectory: .incbin "build/terrain.dir"
landTags = $7f2000
landJobs = $7f5000
.a8
.i16
initLand:
    rep #$20
    stz landHud
    stz landCount
    lda #$ffff
    sta landOrigin
    ldx #$2fe0
:   sta f:landTags,x
    txa
    sec
    sbc #32
    tax
    lda #$ffff
    cpx #$ffe0
    bne :-
    sep #$20
    jsl planLand
    ; The display is still forced blank during boot and resume.
    ldx landCount
    beq @done
    ldy #360
    jsr uploadLand
@done:
    rtl

planLand:
    rep #$20
    lda _scrollY
    and #$fff0
    cmp #18*16
    bcc :+
    lda #17*16
:   asl
    asl
    asl
    sta landRow
    lda _scroll
    lsr
    lsr
    lsr
    and #$fffe
    cmp #53*2
    bcc :+
    lda #52*2
:   ora landRow
    cmp landOrigin
    bne :+
    sep #$20
    rtl
    .a16
:   ldx landOrigin
    stx landOld
    stz landSwap
    sta landOrigin
    tax
    clc
    adc #15*128
    sta landStop
    ; X is a byte index in the directory. Use bank 7F for the tag
    ; and job arrays. Low RAM operands must stay in the bank-zero mirror.
@row:
    txa
    clc
    adc #24
    sta landRow
@col:
    lda f:landDirectory,x
    beq @next
    tay
    phx
    tyx
    ply
    tya
    cmp f:landTags,x
    beq @same
    ; Reserve the bottom of the stack for slots the old view still
    ; needs. Free slots can be prefetched without changing a visible pixel.
    lda f:landTags,x
    pha
    tya
    sta f:landTags,x
    pla
    sec
    sbc landOld
    cmp #15*128
    bcs @free
    and #127
    cmp #24
    bcs @free
    ldx landSwap
    lda f:landJobs,x
    ldx landCount
    sta f:landJobs,x
    ldx landSwap
    inc landSwap
    inc landSwap
    bra @put
@free:
    ldx landCount
@put:
    tya
    sta f:landJobs,x
    inc landCount
    inc landCount
@same:
    tyx
@next:
    inx
    inx
    cpx landRow
    bne @col
    txa
    clc
    adc #128-24
    tax
    cpx landStop
    bcs @done
    jmp @row
@done:
    sep #$20
    rtl

; Reserve time for the animated pointer, shroud and controller read.
; Each terrain job takes two DMA setups. The last batch shares a
; refresh with OAM and sometimes the sidebar. A longer jump may need to
; replace both sets of visible characters. Mask only the playfield
; during that swap, never expose partially replaced tiles.
LAND_BATCH = 2*11   ; queue offsets count bytes, two per block
LAND_OAM = 2*8
LAND_HUD = 2*2
streamLand:
    rep #$20
    lda dmaBudget
    cmp #3200
    sep #$20
    bcc @wait
    cpx #LAND_HUD+1
    bcc @publish
    cpx #LAND_OAM+1
    bcc @panel
    rep #$20
    txa
    sec
    sbc landSwap
    beq @jump
    cmp #LAND_BATCH
    bcc @pre
    lda #LAND_BATCH
@pre:
    tay
    sep #$20
    jsr uploadLand
    sec
    rtl
@jump:
    stz landSwap
    sep #$20
    lda #2
    sta $212c
    ldy #LAND_BATCH
    jsr uploadLand
@wait:
    sec
    rtl
@panel:
    lda landHud
    bne @publish
    dma _hud,$3800,1792,0
    inc landHud
    sec
    rtl
@publish:
    ldy #LAND_OAM
    jsr uploadLand
    clc
    rtl

uploadLand:
    lda #$80
    sta $2115
    ldx #$1801
    stx $4300
@block:
    ldx landCount
    dex
    dex
    stx landCount
    rep #$20
    lda f:landJobs,x
    tax
    lda f:landDirectory+4096,x
    sta $4302
    lda f:landDirectory,x
    sta $2116
    sep #$20
    lda f:landDirectory+8192,x
    sta $4304
    lda #64
    sta $4305
    stz $4306
    lda #1
    sta $420b
    rep #$20
    lda f:landDirectory,x
    clc
    adc #256
    sta $2116
    lda #64
    sta $4305
    sep #$20
    lda #1
    sta $420b
    ldx landCount
    beq @done
    dey
    dey
    bne @block
@done:
    rts
.assert *-landDirectory <= $4000,error,"Terrain code overflow"
.res $4000-(*-landDirectory),$ff
landExtra: .incbin "build/terrain.bin",65536,16384
.segment "LAND1"
landFirst: .incbin "build/terrain.bin",0,32768
.segment "LAND2"
landSecond: .incbin "build/terrain.bin",32768,32768
