; Full-screen presentation, two alternating battery saves and SPC music.
; All far entry points use DBR=0. A is 8 bits, X/Y 16 unless noted.
.include "score.inc"
.segment "TITLE"
titleCard: .incbin "build/title.bin"
.segment "LOADING"
loadingCard: .incbin "build/loading.bin"
.segment "VICTORY"
victoryCard: .incbin "build/victory.bin"
.segment "DEFEAT"
defeatCard: .incbin "build/defeat.bin"
.segment "PAUSE"
pauseCard: .incbin "build/pause.bin"

.segment "LOOKUP"
buttons: .incbin "build/buttons.bin",0,12096
buttonPalette: .incbin "build/buttons.bin",12096
.a8
.i16
; The small command acknowledgements mirror the command on port 0.
musicCommand:
    sta $2140
:   cmp $2140
    bne :-
    lda tokens
    sta $2140
    rts

stopMusic:
    stz musicActive
    stz talkRequest
    stz talkRequest+1
    stz talkLeft
    stz talkLeft+1
    lda #$47
    jsr musicCommand
    rtl

 ; The 4 MiB build leaves the two final banks for graphics and results.
.repeat 6,N
.segment .sprintf("REDTALK%d",N)
.ident(.sprintf("redSpeech%d",N)): .incbin "build/soviet/speech.bin",32768*N,32768
.segment .sprintf("TALK%d",N)
.ident(.sprintf("speech%d",N)): .incbin "build/speech.bin",32768*N,32768
.endrepeat
.segment "LOOKUP"
speechIndex: .incbin "build/speech.idx"
redIndex: .incbin "build/soviet/speech.idx"
HALF_PACKETS=12

; Data uses ports 1..3 after a command acknowledgement. Port zero
; alternates $41/$42. Restore all three latches before ending the burst.
sendPacket:
    sta $2140
:   cmp $2140
    bne :-
    ldy #24
    phb
    lda transferBank
    pha
    plb
@send:
.repeat 2, K
    rep #$20
    lda $8000,x
    sta f:$002141
    sep #$20
    lda $8002,x
    sta f:$002143
    lda #$41+(K&1)
    sta f:$002140
:   cmp f:$002140
    bne :-
    inx
    inx
    inx
.endrepeat
    dey
    beq :+
    jmp @send
:
    plb
    lda tokens+1
    sta $2141
    lda tokens+2
    sta $2142
    lda tokens+3
    sta $2143
    lda #$43
    jmp musicCommand

; Two independent linear slots. Start playback after the first complete
; packet. Each subsequent burst writes 144 bytes while the DSP reads ~103.
 .macro voice channel
.local resume,send,done
    lda talkRequest+channel
    beq resume
    asl
    asl
    xba
    lda _playerSide
    xba
    rep #$20
    tax
    lda f:speechIndex,x
    sta talkOffset+channel*2
    sep #$20
    lda f:speechIndex+2,x
    sta talkBank+channel
    lda f:speechIndex+3,x
    sta talkLeft+channel
    lda #$48+channel
    bra send
resume:
    lda talkLeft+channel
    beq done
    lda #$4a+channel
send:
    ldx talkOffset+channel*2
    pha
    lda talkBank+channel
    sta transferBank
    pla
    jsr sendPacket
    stx talkOffset+channel*2
    dec talkLeft+channel
    lda talkRequest+channel
    beq done
    lda tokens+channel
    eor #$80
    and #$80
    ora talkRequest+channel
    sta tokens+channel
    sta $2140+channel
    stz talkRequest+channel
done:
.endmacro
refillSpeech:
    voice 1
    voice 0
    rtl

packet:
    ldx musicOffset
    lda musicPage
    sta transferBank
    lda #$44
    jsr sendPacket
    cpx #SCORE_PAGE
    bne :+
    ldx #0
    inc musicPage
:   stx musicOffset
    inc musicBlock
    lda musicBlock
    cmp #HALF_PACKETS*2
    bne @done
    stz musicBlock
    rep #$20
    dec musicRings
    bne :+
    lda musicLength
    sta musicRings
    stz musicOffset
    sep #$20
    lda musicFirst
    sta musicPage
:   sep #$20
@done:
    rts

; Both tracks use the same DSP ring. Keep the loop bounds outside
; the snapshot so loading a game can never restore the menu stream.
beginMusic:
    sta musicFirst
    sta musicPage
    stx musicLength
    stx musicRings
    lda #$45
    jsr musicCommand
    ldx #0
    stx musicOffset
    stx musicWraps
    stz musicBlock
    stz musicAge
    stz musicEpoch
:   jsr packet
    lda musicBlock
    cmp #HALF_PACKETS
    bne :-
    lda #$46
    jsr musicCommand
    lda #1
    sta musicActive
    rts

; Called immediately after the first battlefield frame, before NMI.
.i8
startMusic:
    lda musicOn
    beq @off
    rep #$10
    lda #SONG_BANK
    ldx #SONG_RINGS
    jsr beginMusic
    sep #$10
@off:
    rtl

; The DSP wraps after ~31, ~33.5 or ~58 NTSC refreshes depending on rate.
; Refill the opposite half and resynchronize on every ENDX.
.i16
refillMusic:
    lda $2143
    cmp musicEpoch
    beq :+
    sta musicEpoch
    rep #$20
    inc musicWraps
    sep #$20
    stz musicAge
:   inc musicAge
    lda musicAge
    cmp #13
    bcc @write
    cmp #18
    bcc @skip
    cmp #30
    bcs @skip
@write:
    jsr packet
@skip:
    rtl

; The two $8000-byte SRAM slots alternate. Check the committed marker,
; cartridge checksum, generation and payload before touching live state.
; Exclude hardware variables, the cc65 stack, direct page and ROM mirror.
.macro snapshot bank, mode
.local copy, upper, next
    ldx #runtimeStart
    lda #$4d31
    sta checkValue
copy:
.if mode = 1
    lda f:$7e0000,x
    sta f:bank,x
.else
    lda f:bank,x
.if mode = 2
    sta f:$7e0000,x
.endif
.endif
    eor checkValue
    asl
    adc #$2137
    sta checkValue
    inx
    inx
    cpx #$1a00
    bcc copy
    cpx #$2000
    bcs upper
    ldx #$2000
upper:
    cpx #$8000
    bcc copy
.endmacro

.macro inspectSlot bank, id
.local bad, choose
    lda f:bank
    cmp #$5952
    bne bad
    lda f:bank+2
    cmp f:$00ffde
    bne bad
    snapshot bank,0
    lda checkValue
    eor f:bank+4
    cmp f:bank+6
    bne bad
    lda f:bank+4
    ldx generation
    cpx #0
    beq choose
    sec
    sbc generation
    bmi bad
    lda f:bank+4
choose:
    sta generation
    sep #$20
    lda #id
    sta saveBank
    rep #$20
bad:
.endmacro
findSave:
    stz saveBank
    rep #$20
    stz generation
    inspectSlot $700000,$70
    inspectSlot $710000,$71
    sep #$20
    lda saveBank
    rts

.macro storeSlot bank
    lda #0
    sta f:bank
    snapshot bank,1
    lda f:$00ffde
    sta f:bank+2
    lda generation
    sta f:bank+4
    eor checkValue
    sta f:bank+6
    lda #$5952
    sta f:bank
.endmacro
save:
    jsr findSave
    rep #$20
    inc generation
    bne :+
    inc generation
:   sep #$20
    lda saveBank
    cmp #$70
    beq saveSecond
    rep #$20
    storeSlot $700000
    sep #$20
    lda #$70
    bra savedSlot
saveSecond:
    rep #$20
    storeSlot $710000
    sep #$20
    lda #$71
savedSlot:
    sta saveBank
    rts
load:
    jsr findSave
    beq noSlot
    cmp #$71
    beq loadSecond
    rep #$20
    snapshot $700000,2
    bra loadedSlot
loadSecond:
    rep #$20
    snapshot $710000,2
loadedSlot:
    sep #$20
    lda #1
    sta restoreMode
noSlot:
    rts

blank:
    stz $4200
    stz $420c
    lda #$80
    sta $2100
    stz _press
    stz screen
    rts
waitFrame:
    bit $4212
    bmi waitFrame
:   bit $4212
    bpl :-
    rts
fade:
    ldy #0
:   jsr waitFrame
    tya
    sta $2100
    iny
    cpy #16
    bne :-
    rts

.macro card source, alternate
    jsr blank
    dma source,0,28672,^source,alternate
    dma source+28672,$3800,1792,^source,alternate
    stz $2121
    ldx #$2200
    stx $4300
    ldx #.loword(source+30464)
    stx $4302
    factionBank ^source,alternate
    sta $4304
    ldx #512
    stx $4305
    lda #1
    sta $420b
.endmacro

initCard:
    dma menuPointer,$6000,64,^menuPointer
    dma menuPointer+64,$6100,64,^menuPointer
    lda #1
    sta $2105
    lda #$38
    sta $2108
    lda #$58
    sta $2107
    lda #4
    sta $210b
    lda #$63
    sta $2101
    stz $210d
    stz $210d
    stz $210f
    stz $210f
    lda #$ff
    sta $210e
    sta $210e
    sta $2110
    sta $2110
    stz $212e
    stz $212f
    stz $212d
    stz $2131
    stz $2133
    lda #$12
    sta $212c
    stz $2102
    stz $2103
    ldx #128
:   stz $2104
    lda #224
    sta $2104
    stz $2104
    stz $2104
    dex
    bne :-
    ldx #32
:   stz $2104
    dex
    bne :-
    rts

; Button atlas on BG1, above the full-screen BG2 card.
panel:
    dma buttons,$4000,12096,^buttons,^redButtons
    lda #112
    sta $2121
    ldx #$2200
    stx $4300
    ldx #.loword(buttonPalette)
    stx $4302
    factionBank ^buttonPalette,^redButtons
    sta $4304
    ldx #32
    stx $4305
    lda #1
    sta $420b
    ldx #$5800
    stx $2116
    ldx #1024
    rep #$20
    lda #500
:   sta $2118
    dex
    bne :-
    sep #$20
    ; Reserve a transparent tile beyond the strip.
    ldx #$4000+500*16
    stx $2116
    ldx #16
:   stz $2118
    stz $2119
    dex
    bne :-
    lda #$13
    sta $212c
    rts
; X=destination tilemap address, Y=button's first character.
row:
    rep #$20
    tya
    ora #$3c00
    ldy #3
@line:
    stx $2116
    .repeat 14
    sta $2118
    inc
    .endrepeat
    pha
    txa
    clc
    adc #32
    tax
    pla
    dey
    bne @line
    sep #$20
    rts

; The installed arrow occupies columns 0..14 and rows 2..13. Mirror it
; inward at the edges, keeping the tip on the actual controller pixel.
; A holds the OBJ attributes. Write X and return the OAM Y coordinate.
arrowPosition:
    sta pointerAttr
    stz $2102
    stz $2103
    lda _mx
    cmp #241
    bcc :+
    sec
    sbc #15
    pha
    lda pointerAttr
    ora #$40
    sta pointerAttr
    pla
:   sta $2104
    lda _my
    cmp #212
    bcs :+
    sec
    sbc #2
    rts
:   lda pointerAttr
    ora #$80
    sta pointerAttr
    lda _my
    sec
    sbc #13
    rts

menuArrow:
    lda #$38
    jsr arrowPosition
    sta $2104
    stz $2104
    lda pointerAttr
    sta $2104
    rtl

cursor:
    jsr waitFrame
    jsl sampleFar
    jsl menuArrow
    lda _press
    stz _press
    rts
center:
    ldx #170
    stx cursorX
    lda #170
    sta _mx
    stx cursorY
    lda #154
    sta _my
    sta cursorY
    rts

frontEnd:
    lda #1
    sta musicOn
    card titleCard
    jsr initCard
    jsr panel
    jsr center
    jsr fade
    lda #TITLE_BANK
    ldx #TITLE_RINGS
    jsr beginMusic
    lda #1
    sta screen
@loop:
    ; Gameplay NMI is off here. Service the DSP after the cursor OAM write.
    jsr cursor
    pha
    jsl refillMusic
    pla
    and #$21
    beq @loop
    lda _mx
    cmp #72
    bcc @loop
    cmp #184
    bcs @loop
    lda _my
    cmp #144
    bcc @loop
    cmp #192
    bcs @loop
    cmp #168
    bcc @go
    jsr load
    lda restoreMode
    beq :+
    jsl stopMusic
    bra @go
:
    jsr waitFrame
    ldx #$5800+21*32+9
    ldy #7*42
    jsr row
    bra @loop
@go:
    jsr blank
    rtl

loading:
    card loadingCard,^redLoading
    jsr initCard
    jsr fade
    lda #2
    sta screen
    ldy #32
:   jsr waitFrame
    dey
    bne :-
    jsr blank
    rtl
results:
    jsr blank
    lda _outcome
    cmp #1
    beq :+
    jmp @loss
:   card victoryCard,^redVictory
    jmp @show
@loss:
    card defeatCard,^redDefeat
@show:
    jsr initCard
    jsr center
    lda #203
    sta cursorY
    jsr fade
    lda _outcome
    clc
    adc #3
    sta screen
:   jsr cursor
    and #$21
    beq :-
    jsr blank
    rtl

soundRow:
    ldx #$5800+17*32+9
    ldy #3*42
    lda musicOn
    bne :+
    ldy #5*42
:
    jmp row
pauseGame:
    lda _mx
    sta resumeX
    lda _my
    sta resumeY
    jsr blank
    stz musicActive
    jsl stopMusic
    card pauseCard,^redPause
    jsr initCard
    jsr panel
    jsr center
    lda #74
    sta cursorY
    ldx #$5800+8*32+9
    ldy #0
    jsr row
    ldx #$5800+11*32+9
    ldy #42
    jsr row
    ldx #$5800+14*32+9
    ldy #84
    jsr row
    jsr soundRow
    ldx #$5800+20*32+9
    ldy #4*42
    jsr row
    jsr fade
    lda #3
    sta screen
@loop:
    jsr cursor
    bit #$22
    bne @resume
    and #1
    beq @loop
    lda _mx
    cmp #72
    bcc @loop
    cmp #184
    bcs @loop
    lda _my
    cmp #64
    bcc @loop
    cmp #88
    bcc @resume
    cmp #112
    bcc @save
    cmp #136
    bcc @load
    cmp #160
    bcc @sound
    cmp #184
    bcs @loop
    jsr blank
    rtl
@sound:
    lda musicOn
    eor #1
    sta musicOn
    jsr soundRow
    bra @loop
@save:
    jsr restoreCursor
    jsr save
    jsr waitFrame
    ldx #$5800+11*32+9
    ldy #6*42
    jsr row
    bra @loop
@load:
    jsr load
    lda restoreMode
    bne @resume
    jsr waitFrame
    ldx #$5800+14*32+9
    ldy #7*42
    jsr row
    bra @loop
@resume:
    jsr blank
    lda restoreMode
    bne :+ ; loaded coordinates are already in WRAM
    jsr restoreCursor
:
    lda #1
    sta restoreMode
    stz pace
    stz dmaIndex
    stz dmaIndex+1
    rtl

restoreCursor:
    lda resumeX
    sta _mx
    lda resumeY
    sta _my
    rts

.segment "LOOKUP"

; Budget 32 columns per 4-line band, plus the two reserved for the cursor.
; Units precede structures and decoration. Claim a multipart structure
; atomically, restoring the previous line usage if any piece fails.
.import _tier, _parentSlot, _sampleX, _sampleY, _drawMenu, _gridEnd
.import _nextPart, _mobileID, _missed
.a8
.i16
budgetSprites:
    stz culled
    stz pass
    ldx #63
:   stz usedLines,x
    dex
    bpl :-
    ; Store the top band and extra bands of each moving object's exact
    ; sweep. Both intermediate Y positions are between the two endpoints.
    ldx #0
@mark:
    txa
    cmp _tweenCount
    bcs @initHeads
    lda _tweenAddr,x
    lsr
    rep #$20
    and #127
    tay
    asl
    asl
    phx
    tax
    sep #$20
    lda _oam+1,x
    plx
    cmp _tweenY,x
    beq @marked
    bcc :+
    sta bandTemp
    lda _tweenY,x
    bra @range
:   sta bandStart
    lda _tweenY,x
    sta bandTemp
    lda bandStart
@range:
    lsr
    lsr
    phx
    tyx
    sta f:$7f5200,x
    sta bandStart
    lda bandTemp
    clc
    adc #3
    lsr
    lsr
    sec
    sbc bandStart
    sta f:$7f5280,x
    plx
    lda _tier,y
    ora #$80
    sta _tier,y
@marked:
    inx
    bra @mark
; Build stable pass lists backwards. Index 0 is the cursor and
; terminates a list. $7f5300 follows both sweep scratch arrays.
@initHeads:
    ldx #7
:   stz heads,x
    dex
    bpl :-
    ldx #127
@index:
    rep #$20
    txa
    asl
    asl
    tay
    sep #$20
    lda _oam+1,y
    cmp #224
    beq @nextIndex
    lda _tier,x
    and #7
    rep #$20
    and #7
    tay
    sep #$20
    lda heads,y
    sta f:$7f5300,x
    txa
    sta heads,y
@nextIndex:
    dex
    bne @index
@begin:
    rep #$20
    lda pass
    and #7
    tax
    sep #$20
    lda heads,x
    bra @check
@skip:
    lda f:$7f5300,x
@check:
    beq @nextPass
    rep #$20
    and #127
    tax
    sep #$20
    jmp @test
@nextPass:
    inc pass
    lda pass
    cmp #5
    bcc @begin
    ; Suppressed objects must stay hidden through both tween positions.
    ldx #0
@patch:
    txa
    cmp _tweenCount
    bcs @done
    lda _tweenAddr,x
    rep #$20
    and #255
    asl
    tay
    sep #$20
    lda _oam+1,y
    cmp #224
    bne :+
    sta _middleY,x
    sta _tweenY,x
:   inx
    bra @patch
@done:
    rtl
@test:
    stx groupStart
    lda _nextPart,x
    beq @single
    phx
    ldx #62
    rep #$20
:   lda usedLines,x
    sta priorLines,x
    dex
    dex
    bpl :-
    sep #$20
    plx
@single:
    lda _parentSlot,x
    beq @piece
    rep #$20
    and #127
    asl
    asl
    tay
    sep #$20
    lda _oam+1,y
    cmp #224
    bne @piece
    jmp @hide
@piece:
    rep #$20
    txa
    asl
    asl
    tay
    sep #$20
    lda #2
    cpx #12
    bcc :+
    cpx #52
    bcs :+
    asl
:   sta bandCost
    bit _tier,x
    bpl @fixed
    lda f:$7f5200,x
    sta bandStart
    lda f:$7f5280,x
    bra @count
@fixed:
    lda _oam+1,y
    lsr
    lsr
    sta bandStart
    lda _oam+1,y
    and #3
    beq @count
    lda #1
@count:
    clc
    adc bandCost
    adc bandCost
    sta bandCount
    phx
    rep #$20
    and #255
    tax
    lda bandStart
    and #63
    tay
    sep #$20
@room:
    lda usedLines,y
    clc
    adc bandCost
    cmp #33
    bcs @overflow
    iny
    cpy #64
    bcc :+
    ldy #0
:   dex
    bne @room
    lda bandCount
    tax
@fill:
    cpy #0
    bne :+
    ldy #64
:   dey
    lda usedLines,y
    clc
    adc bandCost
    sta usedLines,y
    dex
    bne @fill
    plx
    lda _nextPart,x
    beq @end
    rep #$20
    and #127
    tax
    sep #$20
    jmp @piece
@overflow:
    plx
    ldx groupStart
    lda _nextPart,x
    beq @hide
    ldx #62
    rep #$20
:   lda priorLines,x
    sta usedLines,x
    dex
    dex
    bpl :-
    sep #$20
    ldx groupStart
@hide:
    rep #$20
    txa
    asl
    asl
    tay
    sep #$20
    lda #224
    sta _oam+1,y
    inc culled
    lda _mobileID,x
    beq :+
    rep #$20
    and #255
    tay
    sep #$20
    lda #1
    sta _missed,y
:   lda _nextPart,x
    beq @end
    rep #$20
    and #127
    tax
    sep #$20
    bra @hide
@end:
    ldx groupStart
    jmp @skip

; Pointer pose, price and hover text are sampled on every display refresh.
; Use the published camera and tab until the next complete frame arrives.
livePointer:
    lda #$39
    sta pointerAttr
    lda _mx
    cmp #176
    bcs @plain
    sec
    sbc pointerX
    clc
    adc #6
    cmp #13
    bcs @plain
    lda _my
    sec
    sbc pointerY
    clc
    adc #6
    cmp #13
    bcs @plain
    lda gridHidden
    bne @plain
    lda pointerMode
    bne @center
@plain:
    ; The arrow tip stays on the selected pixel at the right/bottom edges.
    lda gridHidden
    bne @arrow
    inc gridHidden
    lda gridLast
    cmp #53
    bcc @arrow
    ldx #104
    stx $2102
    lda #52
:   pha
    stz $2104
    lda #224
    sta $2104
    stz $2104
    stz $2104
    pla
    inc
    cmp gridLast
    bcc :-
@arrow:
    lda #$39
    jsr arrowPosition
    ldx #0
    bra @place
@center:
    ; A centered sprite cannot be clamped without moving its hotspot.
    ; Switch to the arrow whenever the reticle would cross the screen.
    lda _mx
    cmp #7
    bcc @arrow
    lda _my
    cmp #8
    bcc @arrow
    cmp #216
    bcs @arrow
    stz $2102
    stz $2103
    rep #$20
    lda pointerMode
    and #15
    tax
    sep #$20
    lda _mx
    sec
    sbc #7
    sta $2104
    lda _my
    sec
    sbc #8
@place:
    ldy #224
    pha
    lda _outcome
    beq :+
    pla
    tya
    pha
:   pla
    sta $2104
    lda #$a2
    sta $2104
    lda pointerAttr
    sta $2104
    stz $2102
    stz $2103
    ; Match the MouseControl samples packed by skirmish.sprites.
    lda vblanks
    lsr
    lsr
    lsr
    and f:@mask,x
    clc
    adc f:@base,x
    bra @frame
@base:
    .byte 0,1,9,17,25,33     ; arrow and eight-frame actions
    .byte 41,42,43           ; invalid tool and movement
    .byte 44,48,52,56        ; approach, enter, deploy, field repair
    .byte 60,61,0            ; blocked deploy, blocked enter, reserved
@mask:
    .byte 0,7,7,7,7,7,0,0,0
    .byte 3,3,3,3,0,0,0
@frame:
    inc
    cmp pointerLast
    beq @hover
    sta pointerLast
    dec
    rep #$20
    and #63
    .repeat 7
        asl
    .endrepeat
    clc
    adc #.loword(pointerTiles)
    sta $4302
    sep #$20
    lda #$80
    sta $2115
    ldx #$1801
    stx $4300
    lda #^pointerTiles
    sta $4304
    .repeat 2,R
        ldx #$7a20+R*$100
        stx $2116
        ldx #64
        stx $4305
        lda #1
        sta $420b
    .endrepeat
@hover:
    lda _mx
    sec
    sbc #184
    cmp #64
    bcc :+
    rtl
:
    lsr
    lsr
    lsr
    lsr
    lsr
    sta bandTemp
    lda _my
    sec
    sbc #96
    cmp #96
    bcc :+
    rtl
:   cmp #24
    bcc :+
    sbc #24
    inc bandTemp
    inc bandTemp
    bra :-
:   rep #$20
    lda bandTemp
    and #63
    tax
    sep #$20
    lda hoverSlots,x
    bne :+
    rtl
:
    cmp hoverLive
    beq @map
    sta hoverLive
    dec
    xba
    lda #0
    rep #$20
    asl
    clc
    adc #.loword(hoverTiles)
    sta $4302
    sep #$20
    lda #$80
    sta $2115
    ldx #$1801
    stx $4300
    factionBank ^hoverTiles,^redHover
    sta $4304
    ldx #$5f00
    stx $2116
    ldx #512
    stx $4305
    lda #1
    sta $420b
@map:
    rep #$20
    .repeat 2,R
        ldx #$3b17+32*R
        stx $2116
        .repeat 8,C
            lda #$39f0+8*R+C
            sta $2118
        .endrepeat
    .endrepeat
    sep #$20
@exit:
    rtl

; The active footprint follows the mouse even during a long simulation.
; Generate a neutral silhouette in the inactive WRAM page after PPU writes.
; Only the placement rules in C can authorize a green grid or a build.
outline: .incbin "build/outline.bin"
redOutline: .incbin "build/soviet/outline.bin"
buildOutline:
    stz shapeReady
    lda gridHidden
    beq @off
    lda _mx
    cmp #176
    bcc @build
@off:
    rtl
@build:
    rep #$20
    lda liveShape
    and #255
    asl
    tax
    lda _playerSide
    and #255
    beq :+
    lda f:redOutline,x
    clc
    adc #redOutline-outline
    bra :++
:   lda f:outline,x
:   tax
    lda f:outline+2,x
    sta gridLines
    ; Same inverse projection and rounding as locate().
    lda _mx
    and #255
    clc
    adc viewLeft
    sec
    sbc #496
    sta gridOrigin
    lda _my
    and #255
    clc
    adc viewTop
    asl
    clc
    adc #16
    pha
    clc
    adc gridOrigin
    and #$ffe0
    sta gridU
    pla
    sec
    sbc gridOrigin
    and #$ffe0
    sta gridV
    lda gridU
    sec
    sbc gridV
    cmp #$8000
    ror
    clc
    adc #496
    sec
    sbc viewLeft
    sta gridOrigin
    lda gridU
    clc
    adc gridV
    lsr
    lsr
    sec
    sbc viewTop
    sec
    sbc f:outline,x
    inx
    inx
    inx
    inx
    cmp #$8000
    bcc @prefix
    ; Skip line records above the top of the viewport.
    pha
    clc
    adc gridLines
    sta gridLines
    pla
    asl
    asl
    sta gridU
    txa
    sec
    sbc gridU
    tax
    lda #0
@prefix:
    pha
    txy
    lda shapePage
    eor #$0200
    and #$0200
    sta shapePage
    tax
    pla
    sep #$20
    cmp #128
    bcc :+
    sec
    sbc #127
    pha
    lda #127
    jsr blankRows
    pla
:   cmp #0
    beq :+
    jsr blankRows
:   lda gridLines
    ora #$80
    sta f:$7f0000,x
    inx
    phx
    tyx
    ply
    phb
    lda #$7f
    pha
    plb
    rep #$20
@row:
    .repeat 2,K
        lda f:outline,x
        clc
        adc f:gridOrigin
        cmp #176
        bcc :+
        lda #$00ff
        bra :++
:       sta f:gridU
        xba
        ora f:gridU
:       sta $0000,y
        iny
        iny
        inx
        inx
    .endrepeat
    sep #$20
    lda f:gridLines
    dec
    sta f:gridLines
    beq @tail
    rep #$20
    bra @row
.a8
@tail:
    ; HDMA termination leaves the previous window active. Restore empty
    ; windows first so the last two points cannot streak to the bottom.
    lda #1
    sta $0000,y
    rep #$20
    lda #$00ff
    sta $0001,y
    sta $0003,y
    sep #$20
    lda #0
    sta $0005,y
    plb
    inc shapeReady
    rtl
blankRows:
    sta f:$7f0000,x
    rep #$20
    lda #$00ff
    sta f:$7f0001,x
    sta f:$7f0003,x
    txa
    clc
    adc #5
    tax
    sep #$20
    rts
