.setcpu "65816"
.smart
.include "audio.inc"
.include "red.inc"
.include "capacity.inc"
.importzp sp
.import _dirtyRow
.import _refreshMap, _openMap, _frame, _oam, _hud, _sounds, _scroll, _scrollY, _explored
.import _mx, _my, _buttonX, _buttonY, _endX, _endY, _press, _restart, _cursorMode
.import _tool, _placing, _outcome, _middleX, _middleY, _sightMask
.import _tweenCount, _tweenAddr, _tweenX, _tweenY
.import _difficulty, _funds, _escort, _playerSide, _gameSpeed, alliedRules
.export setupOpen
.import _dmaEnd, _dmaJobs
.export clocks, resultClips, streamedCue, dmaBytes, lateNmi
.export reset, ground, world, colors, sidebar, units, audioA, audioB
.export pace
.export vblanks, ready, busyFrames, peakFrames, cursorX, cursorY
.segment "SHARED"
vblanks: .res 2
ready: .res 1
busyFrames: .res 1
peakFrames: .res 1
setupOpen: .res 1
pace: .res 1
sector: .res 2
pad: .res 2
button: .res 1
old: .res 1
cursorX: .res 2
cursorY: .res 2
tokens: .res 4
paintMask: .res 1
dmaIndex: .res 2
dmaBudget: .res 2
dmaBytes: .res 2
lateNmi: .res 1
streamedCue: .res 1
pendingCue: .res 1
sequence: .res 1
; Channel 1 writes both color windows from at most eight runs of
; scanlines. Each run has a count, WH0..WH3 and a final terminator.
boxTable: .res 41
boxLeft: .res 1
boxRight: .res 1
boxTop: .res 1
boxBottom: .res 1
boxWidth: .res 1
window: .res 4
screen: .res 1
restoreMode: .res 1
saveBank: .res 1
generation: .res 2
checkValue: .res 2
musicOn: .res 1
musicActive: .res 1
musicAge: .res 1
musicEpoch: .res 1
musicBlock: .res 1
musicRings: .res 2
musicLength: .res 2
musicFirst: .res 1
.res 1                       ; keep snapshot words aligned
.export musicFirst,musicLength
musicPage: .res 1
musicOffset: .res 2
musicWraps: .res 2
ends: .res 1
talkRequest: .res 2
talkLeft: .res 2
talkOffset: .res 4
talkBank: .res 2
transferBank: .res 1
pointerAttr: .res 1
pointerLast: .res 1
pointerMode: .res 1
pointerX: .res 1
pointerY: .res 1
hoverSlots: .res 8
.res 1 ; keep runtimeStart word aligned
hoverLive: .res 1
gridLast: .res 1
gridHidden: .res 1
usedLines: .res 64
priorLines: .res 64
groupStart: .res 2
bandStart: .res 1
bandCount: .res 1
bandCost: .res 1
pass: .res 1
heads: .res 8
culled: .res 1
bandTemp: .res 1
liveShape: .res 1
shapeReady: .res 1
shapePage: .res 2
viewLeft: .res 2
viewTop: .res 2
gridU: .res 2
gridV: .res 2
gridOrigin: .res 2
gridLines: .res 2
; The interrupt owns the producer index, the simulation owns the consumer.
; Keep pending physical input out of battery saves.
resumeX: .res 1
resumeY: .res 1
inputHead: .res 1
inputTail: .res 1
edges: .res 1
heldX: .res 1
heldY: .res 1
inputFlags: .res 32
inputX: .res 32
inputY: .res 32
.res 1 ; keep snapshot word aligned
landOrigin: .res 2
landCount: .res 2
landRow: .res 2
landStop: .res 2
landOld: .res 2
landSwap: .res 2
landHud: .res 2
.export landCount, landOrigin
runtimeStart:
.export screen, saveBank, generation, musicOn, musicActive, musicWraps, musicPage, musicBlock, musicEpoch
.segment "HARDWARE"
.macro patchPositions xs,ys
    stz $2103
    ldx #0
:
    txa
    cmp _tweenCount
    bcs :+
    lda _tweenAddr,x
    sta $2102
    lda xs,x
    sta $2104
    lda ys,x
    sta $2104
    inx
    bra :-
:
.endmacro
; Transfer one complete static bank or one published WRAM buffer.
.macro factionBank bank, alternate
    .ifblank alternate
        lda #bank
    .else
        lda _playerSide
        beq :+
        lda #alternate
        bra :++
:       lda #bank
:
    .endif
.endmacro
.macro dma source, destination, amount, bank, alternate
    lda #$80
    sta $2115
    ldx #destination
    stx $2116
    ldx #$1801
    stx $4300
    ldx #.loword(source)
    stx $4302
    factionBank bank, alternate
    sta $4304
    ldx #amount
    stx $4305
    lda #1
    sta $420b
.endmacro
.a8
.i8
reset:
    sei
    clc
    xce
    cld
    rep #$30
    ldx #$1fff
    txs
    lda #0
    tcd
    sep #$20
    sta $4200
    sta $420c
    lda #$80
    sta $2100
    lda #1
    sta $420d                 ; enable FastROM in the high mirror
    jsr bootAudio
again:
    ; A warm start clears the CPU token history. Synchronize the input
    ; latches as well, so the first command is always a new edge.
    stz $2140
    stz $2141
    stz $2142
    stz $2143
    sep #$20
    rep #$10
    stz $4200
    lda #$80
    sta $2100
    ldx #$1dfa
    rep #$20
    lda #0
:   sta $0000,x
    dex
    dex
    bpl :-
    ; The CPU sees bank $7e during C calls. Mirror ROM0 constants
    ; above $8000 and keep interrupts, the stack and DMA sources low.
    ldx #$5ffe
:   sta f:$7e2000,x
    dex
    dex
    bpl :-
    lda #$7fff
    ldx #$8000
    ldy #$8000
    .byte $54,$7e,$00  ; MVN from bank zero to WRAM
    phk
    plb
    lda #$1efa
    sta sp
    sep #$20
    jsl frontEnd
    lda restoreMode
    bne reloadVideo
    jsr setup
reloadVideo:
    ; A load from pause can switch houses. Install the entire near-table
    ; image before refreshMap sees restored objects. MVN changes DBR.
    rep #$10
    lda _playerSide
    beq @allied
    rep #$20
    ldx #.loword(redRules)
    ldy #alliedRules
    lda #redRulesEnd-redRules-1
    .byte $54,$7e,^redRules
    bra @installed
@allied:
    rep #$20
    ldx #alliedRules
    ldy #alliedRules
    lda #redRulesEnd-redRules-1
    .byte $54,$7e,$00
@installed:
    phk
    plb
    sep #$20
    stz shapeReady
    stz liveShape
    stz pointerLast
    stz hoverLive
    stz inputHead
    stz inputTail
    stz _press
    rep #$10
    jsl loading
    stz $2121
    ldx #$2200
    stx $4300
    ldx #.loword(colors)
    stx $4302
    factionBank 1,^redColors
    sta $4304
    ldx #512
    stx $4305
    lda #1
    sta $420b
    dma ground,0,24576,1
    dma sidebar,$4000,16384,2,^redSidebar
    dma units,$6000,16384,2,^redUnits
    ; Clear both maps to the reserved transparent character.
    ldx #$3000
    stx $2116
    ldx #4096
:   stz $2118
    stz $2119
    dex
    bne :-
    lda #$11
    sta $2105
    lda #$31
    sta $2107
    lda #$38
    sta $2108
    lda #$40
    sta $210b
    lda #$63
    sta $2101
    stz $2106
    stz $420c
    lda #$aa
    sta $2125
    stz $212b
    lda #$ff
    sta $2132
    lda #$10
    sta $2130
    stz $2131
    stz $2133
    stz $212d
    stz $212e
    stz $212f
    stz $210d
    stz $210d
    lda #11
    sta $210e
    stz $210e
    stz $210f
    stz $210f
    lda #$ff
    sta $2110
    sta $2110
    lda #$13
    sta $212c
    sep #$30
    ldx #80
    stx cursorX
    ldx #116
    stx cursorY
    phb
    lda #$7e
    pha
    plb
    lda restoreMode
    beq :+
    stz restoreMode
    lda _mx
    sta cursorX
    lda _my
    sta cursorY
    jsl f:refreshBridge + (.bank(refreshBridge) << 16)
    bra @rendered
:   jsl f:openMapBridge + (.bank(openMapBridge) << 16)
    jsl f:frameBridge + (.bank(frameBridge) << 16)
@rendered:
    plb
    rep #$10
    jsl budgetSprites
    jsl initLand
    sep #$10
    jsl startMusic
    rep #$10
    ldx #0
:   lda _explored,x
    beq :+
    phx
    jsr paint
    plx
:   inx
    cpx #128
    bne :--
    lda #1
    sta ready
    lda $4210
    lda #$80
    sta $4200
    sep #$30
@wait:
    wai
    lda ready
    bne @wait
    lda pendingCue
    beq :+
    jsr resultAudio
:   lda _gameSpeed
    beq @normal
    lda pace
    bne @wait
    bra @simulateOrEnd
@normal:
    lda pace
    ; On Normal only, start at 2 if there is no queued input or motion
    ; of the pointer. Otherwise use 1, after the last position patch.
    ; awaitTween protects the shared sprite arrays in the early case.
    cmp #2
    bcc @goNow
    cmp #3
    bcs @wait
    lda _sampleX
    cmp _mx
    bne @wait
    lda _sampleY
    cmp _my
    bne @wait
    lda button
    bne @wait
    lda inputHead
    cmp inputTail
    bne @wait
@goNow:
    ; Keep the early economy close to eight refreshes per update.
    lda busyFrames
    cmp #8
    bcc @wait
@simulateOrEnd:
    lda _outcome
    beq @playing
    inc ends
    lda ends
    cmp #140
    bcc @wait
    rep #$10
    jsl results
    jmp again
@playing:
    jsr takeInput
    lda _press
    and #32
    bne @pause
    lda _press
    and #1
    beq @simulate
    lda _buttonX
    cmp #176
    bcc @simulate
    lda _buttonY
    cmp #16
    bcs @simulate
@pause:
    rep #$10
    jsl pauseGame
    lda restoreMode
    beq :+
    jmp reloadVideo
:   jmp again
@simulate:
    stz busyFrames
    phb
    lda #$7e
    pha
    plb
    jsl f:frameBridge + (.bank(frameBridge) << 16)
    plb
    rep #$10
    jsl budgetSprites
    jsl planLand
    sep #$10
    ; Publish the result and all resident effects immediately. Load
    ; the matching EVA sample only after NMI has consumed this frame.
    lda _sounds+1
    cmp #WIN_ID
    beq @defer
    cmp #LOSE_ID
    bne :+
@defer:
    sta pendingCue
    stz _sounds+1
:   lda _restart
    beq :+
    jmp again
:   lda busyFrames
    cmp peakFrames
    bcc :+
    sta peakFrames
:   lda #1
    sta ready
    jmp @wait

; Reveal a 4x4 tile sector in one of the two horizontal screen maps.
.a8
.i16
paint:
    lda #2
    sta _explored,x
    lda _sightMask,x
    sta paintMask
    rep #$20
    txa
    asl
    tax
    lda f:offsets,x
    pha
    ora #$3000
    tay
    pla
    asl
    tax
    .repeat 4,R
        sty $2116
        .repeat 4,C
            lda paintMask
            and #(1 << ((R/2)*2+C/2))
            beq :+
            lda f:world+64*R+2*C,x
            and #$7fff          ; clear the converter's boundary flag
            bra :+++
:           lda f:world+64*R+2*C,x
            bpl :+
            lda #0              ; no dithered fog outside the map
            bra :++
:           phx
            lda paintMask
            and #15
            asl
            tax
            lda f:fog+32*(R*4+C),x
            plx
:           sta $2118
        .endrepeat
        tya
        clc
        adc #32
        tay
    .endrepeat
    sep #$20
    rts

nmi:
    phb
    phk
    plb
    rep #$30
    pha
    phx
    phy
    sep #$20
    lda $4210
    rep #$20
    inc vblanks
    sep #$20
    inc busyFrames
    lda pace
    beq :+
    dec pace
:   lda ready
    bne :+
    jmp @partial
:
    ; Never publish a changed slot before all its tile rows are resident.
    ; Small updates share the HUD VBlank. Larger lists get a separate pass.
    jsr streamArt
    ldx dmaIndex
    cpx _dmaEnd
    beq :+
    jmp @partial
:   rep #$20
    lda _dirtyRow
    bmi @fullBudget
    lda landCount
    bne @fullBudget
    lda dmaBudget
    cmp #1400
    sep #$20
    bcs @publish
    jmp @partial
@fullBudget:
    rep #$20
    lda dmaBudget
    ; Reserve room for the full HUD, pointer, shroud and audio latches.
    ; A 384-byte production clock costs 480 including setup. Upload it
    ; separately instead of risking an overrun on a busy combat frame.
    cmp #2800
    sep #$20
    bcs :+
    jmp @partial
:
    ; Finish OBJ streaming first. The terrain queue belongs to this
    ; camera only. Do not publish the new origin before all rows arrive.
    ldx landCount
    beq :+
    jsl streamLand
    bcc :+
    jmp @partial
:
@publish:
    stz dmaIndex
    stz dmaIndex+1
    lda _scroll
    sta $210d
    lda _scroll+1
    sta $210d
    rep #$20
    lda _scrollY
    dec
    sep #$20
    sta $210e
    xba
    sta $210e
    lda landHud
    beq :+
    jmp @stripDone
:
    ldx _dirtyRow
    bpl @strip
    dma _hud,$3800,1792,0
    bra @stripDone
@strip:
    ; Credits, then the two rows under the live hover overlay.
    ; At most one production row can change on this path.
    dma _hud+112,$3838,10,0
    dma _hud+1582,$3b17,80,0
    ldx _dirtyRow
    beq @stripDone
    rep #$20
    txa
    ora #$3800
    sta $2116
    txa
    asl
    clc
    adc #_hud
    sta $4302
    ldx #20
    stx $4305
    sep #$20
    lda #1
    sta $420b
@stripDone:
    stz landHud
    lda #$13
    sta $212c
    ldx _scroll
    stx viewLeft
    ldx _scrollY
    stx viewTop
    lda _placing
    sta liveShape
    stz shapeReady
    lda _sampleX
    sta pointerX
    lda _sampleY
    sta pointerY
    lda _cursorMode
    sta pointerMode
    ; Publish the exact eight hit targets together with the HUD. Never
    ; read the next simulation frame's changing menu during pointer DMA.
    rep #$20
    .repeat 4,I
        lda _drawMenu+2*I
        sta hoverSlots+2*I
    .endrepeat
    sep #$20
    lda _gridEnd
    sta gridLast
    stz gridHidden
    stz $2102
    stz $2103
    ldx #$0400
    stx $4300
    ldx #_oam
    stx $4302
    stz $4304
    ldx #544
    stx $4305
    lda #1
    sta $420b
    ldx #3
@snd:
    lda _sounds,x
    beq :+
    cpx #2
    bcs @resident
    stz talkLeft,x
    sta talkRequest,x
    bra @clear
@resident:
    lda tokens,x
    eor #$80
    and #$80
    ora _sounds,x
    sta tokens,x
    sta $2140,x
@clear:
    stz _sounds,x
:   dex
    bpl @snd
    stz ready
    rep #$20
    lda _gameSpeed
    and #255
    tax
    sep #$20
    lda f:frameDelay,x
    sta pace
    lda #15
    sta $2100
@partial:
    ; The main loop may resume after the last position patch at pace 1. Patch
    ; only the position words of published, moving OBJ entries.
    lda pace
    cmp #3
    beq @middle
    cmp #1
    bne @input
    patchPositions _tweenX, _tweenY
    bra @input
@middle:
    patchPositions _middleX, _middleY
@input:
    jsr readController
    jsr pushInput
    jsl livePointer
    jsr marquee
    ldy #20
@next:
    ldx sector
    inx
    cpx #128
    bcc :+
    ldx #0
:   stx sector
    lda _explored,x
    cmp #1
    beq @found
    dey
    bne @next
    bra @return
@found:
    jsr paint
@return:
    ; Sticky deadline flag for emulator and hardware timing checks.
    lda $4212
    bmi :+
    lda #1
    sta lateNmi
:   lda musicActive
    beq :+
    ; This transfer uses only the APU ports, after the PPU deadline.
    jsl refillMusic
:
    lda _outcome
    bne :+
    jsl refillSpeech
:
    lda liveShape
    beq :+
    jsl buildOutline
:
    rep #$30
    ply
    plx
    pla
    plb
    rti

; Manual 16/32-bit polling. Store both edges, including clicks shorter than a tick.
.a8
.i16
; Generate the outline at input rate, independent of the OAM budget
; and of simulation stalls. Clamp the endpoint to the battlefield.
marquee:
    stz $420c
    stz $2131
    stz $212e
    lda liveShape
    beq @normal
    lda _tool
    ora _outcome
    bne @none
    lda _mx
    cmp #176
    bcs @none
    lda shapeReady
    beq @none
    ldx #$2604
    stx $4310
    ldx shapePage
    stx $4312
    lda #$7f
    sta $4314
    jmp enableWindow
@none:
    rts
@normal:
    lda _tool
    ora _placing
    ora _outcome
    bne @off
    lda button
    and #3
    cmp #1
    bne @off
    lda heldX
    cmp #176
    bcs @off
    sta boxLeft
    lda _mx
    cmp #176
    bcc :+
    lda #175
:   cmp boxLeft
    bcs :+
    ldy boxLeft
    sta boxLeft
    tya
:   sta boxRight
    sec
    sbc boxLeft
    sta boxWidth
    lda heldY
    sta boxTop
    lda _my
    cmp boxTop
    bcs :+
    ldy boxTop
    sta boxTop
    tya
:   sta boxBottom
    sec
    sbc boxTop
    cmp #5
    bcs @draw
    lda boxWidth
    cmp #5
    bcs @draw
@off:
    rts
@draw:
    ldx #0
    jsr emptyWindow
    lda boxTop
    jsr windowRun
    jsr edge
    lda boxBottom
    sec
    sbc boxTop
    beq @tail
    dec
    pha
    lda boxLeft
    sta window+1
    lda boxRight
    sta window+2
    sta window+3
    pla
    jsr windowRun
    jsr edge
@tail:
    jsr emptyWindow
    lda #224
    sec
    sbc boxBottom
    jsr windowRun
    stz boxTable,x
    ldx #$2604
    stx $4310
    ldx #boxTable
    stx $4312
    stz $4314
enableWindow:
    ; Mask OBJ on the perimeter. OBJ palettes 0..3 bypass color math.
    lda #$10
    sta $212e
    lda #$3f
    sta $2131
    lda #2
    sta $420c
    rts
emptyWindow:
    ldy #$00ff
    sty window
    sty window+2
    rts
edge:
    jsr emptyWindow
    ldy boxLeft
    sty window
    lda #1
windowRun:
    beq @done
    cmp #128
    bcc @write
    sec
    sbc #127
    pha
    lda #127
    jsr @write
    pla
@write:
    sta boxTable,x
    rep #$20
    lda window
    sta boxTable+1,x
    lda window+2
    sta boxTable+3,x
    sep #$20
    inx
    inx
    inx
    inx
    inx
@done:
    rts

; C emits homogeneous rows, with no LoROM bank crossing. A job costs
; width + 96 per row including setup. Only consume complete rectangles.
; DMA channel 0 advances its source automatically, destination is in words.
streamArt:
    lda #$80
    sta $2115
    ldx #$1801
    stx $4300
    rep #$20
    ldx dmaIndex
    bne :+
    stz dmaBytes
:   lda #3200
    sta dmaBudget
@next:
    cpx _dmaEnd
    beq @done
    lda dmaBudget
    sec
    sbc _dmaJobs+8,x
    bcc @done
    sta dmaBudget
    lda _dmaJobs,x
    sta $4302
    sep #$20
    lda _dmaJobs+6,x
    bne @bank
    factionBank ^clocks,^redClocks
@bank:
    sta $4304
    rep #$20
    lda _dmaJobs+2,x
    tay
@row:
    sty $2116
    lda _dmaJobs+4,x
    sta $4305
    clc
    adc dmaBytes
    sta dmaBytes
    sep #$20
    lda #1
    sta $420b
    dec _dmaJobs+7,x
    rep #$20
    beq @advance
    tya
    clc
    adc #$100
    tay
    bra @row
@advance:
    txa
    clc
    adc #10
    tax
    bra @next
@done:
    stx dmaIndex
    sep #$20
    rts

read16:
    ldy #16
:   lda $4016
    lsr
    rep #$20
    rol pad
    sep #$20
    dey
    bne :-
    rts
; Menus poll synchronously. In a match the NMI queues edges with the
; coordinates sampled on that refresh, even while C is still rendering.
sample:
    jsr readController
    lda edges
    sta _press
    rts
readController:
    stz edges
    lda #1
    sta $4016
    nop
    nop
    stz $4016
    jsr read16
    lda pad
    and #15
    cmp #1
    bne @joy
    lda pad
    and #$c0
    lsr
    lsr
    lsr
    lsr
    lsr
    lsr
    ; A simultaneous mouse chord sends the gamepad X command. It never
    ; consumes a production slot or starts a drag on the map.
    cmp #3
    bne :+
    lda #8
:   sta button
    jsr read16
    lda pad
    jsr signed
    clc
    adc cursorX
    jsr putX
    .a8
    lda pad+1
    jsr signed
    clc
    adc cursorY
    jsr putY
    .a8
    bra @edges
@joy:
    stz button
    lda pad+1
    and #$10
    beq :+
    lda #32
    sta button
:
    lda pad
    and #$80
    beq :+
    inc button
:   lda pad+1
    and #$80
    beq :+
    lda button
    ora #2
    sta button
:   lda pad
    and #$40
    beq :+
    lda button
    ora #8
    sta button
:   lda pad+1
    and #$40
    beq :+
    lda button
    ora #16
    sta button
:   lda pad+1
    and #3
    tax
    rep #$20
    txa
    and #3
    asl
    tax
    lda f:arrows,x
    clc
    adc cursorX
    jsr putX
    .a8
    lda pad+1
    and #12
    lsr
    rep #$20
    and #6
    tax
    lda f:arrows,x
    clc
    adc cursorY
    jsr putY
    .a8
@edges:
    lda button
    eor old
    and button
    beq :+
    sta edges
    lda _mx
    sta heldX
    lda _my
    sta heldY
:   lda button
    eor old
    and old
    and #3
    beq @sampled
    lsr
    bcc :+
    pha
    lda edges
    ora #4
    sta edges
    pla
:   beq @sampled
    lda edges
    ora #64
    sta edges
@sampled:
    lda button
    sta old
    rts

; A is 8 bits, indexes are 16 bits. Always leave a slot for button-up.
pushInput:
    lda edges
    beq @done
    lda inputTail
    inc
    and #31
    cmp inputHead
    beq @done
    pha
    lda edges
    and #68
    bne @write
    pla
    pha
    inc
    and #31
    cmp inputHead
    bne @write
    pla
    rts
@write:
    lda inputTail
    rep #$20
    and #31
    tax
    sep #$20
    lda edges
    sta inputFlags,x
    lda _mx
    sta inputX,x
    lda _my
    sta inputY,x
    pla
    sta inputTail
@done:
    rts

; One command per published state. Merge a matching release when a
; whole click arrived between updates, preserving the two drag endpoints.
.i8
takeInput:
    stz _press
    ldx inputHead
    cpx inputTail
    beq @done
    lda inputFlags,x
    sta _press
    and #3
    beq @release
    lda inputX,x
    sta _buttonX
    lda inputY,x
    sta _buttonY
    lda _press
    and #68
    bne @release
    jsr @next
    cpx inputTail
    beq @done
    lda _press
    and #1
    beq :+
    lda #4
    bra @match
:   lda #64
@match:
    cmp inputFlags,x
    bne @done
    ora _press
    sta _press
@release:
    lda inputX,x
    sta _endX
    lda inputY,x
    sta _endY
@next:
    txa
    inc
    and #31
    tax
    sta inputHead
@done:
    rts
.i16
signed:
    bmi @neg
    rep #$20
    and #127
    rts
@neg:
    rep #$20
    and #127
    eor #$ffff
    inc
    rts
putX:
    bpl :+
    lda #0
:   cmp #256
    bcc :+
    lda #255
:   sta cursorX
    sep #$20
    sta _mx
    rts
.a16
putY:
    bpl :+
    lda #0
:   cmp #224
    bcc :+
    lda #223
:   sta cursorY
    sep #$20
    sta _my
    rts

; End-of-match transfer. The frame has been consumed (ready=0), so the
; interrupt can poll the mouse but cannot send competing sound commands.
; The mixer acknowledges a pair only after writing both bytes to ARAM.
.a8
.i8
resultAudio:
    stz musicActive
    jsl stopMusic
    ; Allow the mixer to latch the previous NMI's explosion first.
    wai
    lda pendingCue
    cmp #LOSE_ID
    beq @lose
    rep #$10
    ldx #0
    lda _playerSide
    beq :+
    ldy #RED_WIN_SIZE/2
    bra @open
:   ldy #WIN_SIZE/2
    bra @open
@lose:
    rep #$10
    lda _playerSide
    beq :+
    ldx #RED_WIN_SIZE
    ldy #RED_LOSE_SIZE/2
    bra @open
:   ldx #WIN_SIZE
    ldy #LOSE_SIZE/2
@open:
    lda #$40
    sta $2140
:   cmp $2140
    bne :-
    lda #$41
    sta sequence
@pair:
    lda _playerSide
    beq @blue
    rep #$20
    lda f:redResults,x
    bra @word
@blue:
    rep #$20
    lda f:resultClips,x
@word:
    sta $2141
    sep #$20
    lda sequence
    sta $2140
:   cmp $2140
    bne :-
    eor #3
    sta sequence
    inx
    inx
    dey
    bne @pair
    lda tokens+1
    sta $2141
    lda tokens+2
    sta $2142
    lda #$43
    sta $2140
:   cmp $2140
    bne :-
    lda tokens
    sta $2140
    lda pendingCue
    sta streamedCue
    lda tokens+1
    eor #$80
    and #$80
    ora pendingCue
    sta tokens+1
    sta $2141
    stz pendingCue
    sep #$10
    rts

; IPL protocol, one block at $0200. The loader is never used on warm restart.
.i16
bootAudio:
    lda #$aa
:   cmp $2140
    bne :-
    lda #$bb
:   cmp $2141
    bne :-
    ldx #$200
    stx $2142
    lda #1
    sta $2141
    lda #$cc
    sta $2140
:   cmp $2140
    bne :-
    ldx #0
@send:
    cpx #$8000
    bcc @lo
    lda f:audioB-$8000,x
    bra @data
@lo:
    lda f:audioA,x
@data:
    sta $2141
    txa
    sta $2140
:   cmp $2140
    bne :-
    inx
    cpx #APU_SIZE
    bne @send
    ldx #$200
    stx $2142
    stz $2141
    inc
    inc
    bne :+
    inc
:   sta $2140
    lda #$71
:   cmp $2140
    bne :-
    rts
irq:
    rti
.i16
sampleFar:
    jsr sample
    rtl
; During setup BG2 borrows the ground character area. No simulation,
; audio requests or competing transfers run until the player confirms.
.a8
.i16
setup:
    lda #1
    sta _difficulty
    inc
    sta _funds
    sta _escort
    ldx #164
    stx cursorX
    ldx #207
    stx cursorY
    stz _press
    stz $2121
    ldx #$2200
    stx $4300
    ldx #.loword(menuPalette)
    stx $4302
    lda #^menuPalette
    sta $4304
    ldx #512
    stx $4305
    lda #1
    sta $420b
    dma menuTiles,0,28672,^menuTiles
    dma menuPointer,$6000,64,^menuPointer
    dma menuPointer+64,$6100,64,^menuPointer
    lda #1
    sta $2105
    lda #$38
    sta $2108
    stz $210b
    lda #$63
    sta $2101
    stz $210f
    stz $210f
    lda #$ff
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
    jsr menuDraw
    lda #1
    sta setupOpen
@loop:
    ; Setup polls the display directly. Refill once per poll, after VRAM.
    jsl refillMusic
@await:
    bit $4212
    bmi @await
:   bit $4212
    bpl :-
    jsr sample
    jsl menuArrow
    lda #15
    sta $2100
    lda _press
    stz _press
    bit #16
    beq :+
    lda _playerSide
    eor #1
    bra @side
:   and #1
    beq @loop
    lda _my
    cmp #24
    bcc @loop
    cmp #96
    bcs @options
    lda _mx
    sec
    sbc #8
    cmp #64
    bcc @allies
    sbc #176
    cmp #64
    bcs @loop
    lda #1
    bra @side
@allies:
    lda #0
@side:
    sta _playerSide
    jmp @draw
@options:
    lda _mx
    cmp #80
    bcs @rows
    cmp #8
    bcc @loop
    cmp #72
    bcs @loop
    lda _my
    cmp #192
    bcc @loop
    cmp #216
    bcs @loop
    inc _gameSpeed
    lda _gameSpeed
    cmp #3
    bcc @draw
    stz _gameSpeed
    bra @draw
@rows:
    cmp #248
    bcc :+
    jmp @loop
:
    ldx #0
    cmp #136
    bcc :+
    inx
    cmp #192
    bcc :+
    inx
:   lda _my
    and #31
    cmp #24
    bcc :+
    jmp @loop
:
    lda _my
    cmp #192
    bcs @start
    cmp #128
    bcs :+
    txa
    sta _difficulty
    bra @draw
:   cmp #160
    bcs :+
    txa
    sta _funds
    bra @draw
:   txa
    sta _escort
@draw:
    jsr menuDraw
    jmp @loop
@start:
    lda _mx
    cmp #176
    bcc :+
    jmp @loop
:
    lda #$80
    sta $2100
    stz setupOpen
    jsl stopMusic
    stz _press
    rts

menuDraw:
    dma menuMap,$3800,1792,^menuMap
    ; Reuse the tile DMA mode above. Each speed has two consecutive
    ; 256-byte rows in ROM, separated by a full 32-tile row in VRAM.
    lda _gameSpeed
    xba
    lda #0
    rep #$20
    asl
    clc
    adc #.loword(speedRows)
    sta $4302
    sep #$20
    lda #^speedRows
    sta $4304
    .repeat 2,R
        ldx #(769+32*R)*16
        stx $2116
        ldx #256
        stx $4305
        lda #1
        sta $420b
    .endrepeat
    ldx #289
    lda _playerSide
    beq :+
    ldx #311
:   rep #$20
    txa
    ldy #3
@sideRow:
    pha
    ora #$3800
    sta $2116
    pla
    ora #$1400
    ldx #8
:   sta $2118
    inc
    dex
    bne :-
    and #$3ff
    clc
    adc #24
    dey
    bne @sideRow
    sep #$20
    lda _difficulty
    ldx #394
    jsr highlight
    lda _funds
    ldx #522
    jsr highlight
    lda _escort
    ldx #650
highlight:
    ; X is the tile number at the beginning of a row of three buttons.
    rep #$20
    and #3
    tay
    txa
    cpy #0
    beq @chosen
:   clc
    adc #7
    dey
    bne :-
@chosen:
    ldy #3
@row:
    pha
    ora #$3800
    sta $2116
    pla
    ora #$1400
    ldx #7
:   sta $2118
    inc
    dex
    bne :-
    and #$3ff
    clc
    adc #25
    dey
    bne @row
    sep #$20
    rts

hardwareEnd:
.segment "RODATA"
frameDelay: .byte 5,4,7
arrows: .word 0,2,$fffe,0
offsets:
.repeat 128,N
    .word (N/16)*128+((N&15)/8)*1024+(N&7)*4
.endrepeat
.segment "TERRAIN"
ground: .incbin "build/ground.chr"
world: .incbin "build/world.map"
fog: .incbin "build/fog.bin"
colors: .incbin "build/colors.bin"
.segment "VOICES"
hoverTiles: .incbin "build/hover.bin"
resultClips: .incbin "build/results.brr"
.include "views.inc"
.segment "GRAPHICS"
clocks: .incbin "build/clocks.chr"
pointerTiles: .incbin "build/pointers.bin"
.assert .loword(clocks)=$8000, lderror, "Unaligned cameos"
.segment "SETUP"
menuTiles: .incbin "build/menu.chr"
menuMap: .incbin "build/menu.map"
menuPalette: .incbin "build/menu.pal"
menuPointer: .incbin "build/pointer.chr"
speedRows: .incbin "build/speed.chr"
.segment "REDRULES"
redRules: .incbin "build/soviet/rules.bin"
redRulesEnd:
.segment "REDART"
redSidebar: .incbin "build/soviet/panel.chr"
redUnits: .incbin "build/soviet/actors.chr"
.segment "REDUI"
redClocks: .incbin "build/soviet/clocks.chr"
.res 24576+4096+512-24192,0
redColors: .incbin "build/soviet/colors.bin"
.segment "REDVOICE"
redHover: .incbin "build/soviet/hover.bin"
redResults: .incbin "build/soviet/results.brr"
.segment "REDLOOKUP"
redScores: .incbin "build/soviet/scores.bin"
redButtons: .incbin "build/soviet/buttons.bin"
.segment "REDLOAD"
redLoading: .incbin "build/soviet/loading.bin"
.segment "REDWIN"
redVictory: .incbin "build/soviet/victory.bin"
.segment "REDLOSS"
redDefeat: .incbin "build/soviet/defeat.bin"
.segment "REDPAUSE"
redPause: .incbin "build/soviet/pause.bin"
.segment "ART"
sidebar: .incbin "build/panel.chr"
units: .incbin "build/actors.chr"
.segment "MIXER"
audioA: .incbin "build/audio.bin",0,$8000
.segment "SAMPLES"
audioB: .incbin "build/audio.bin",$8000
.segment "VECTOR"
.byte "SKIRMISH             "
.byte $30,2,ROM_EXPONENT,6,1,$33,0
.word $ffff,0
.word 0,0,irq,irq,irq,nmi,0,irq
.word 0,0,irq,0,irq,nmi,reset,irq

; Only the program bank changes. each cc65 near call stays local, DBR
; stays zero for constants and RAM, and native RTI restores the caller.
.segment "RENDER"
refreshBridge:
    jsr _refreshMap
    rtl
openMapBridge:
    jsr _openMap
    rtl
frameBridge:
    jsr _frame
    rtl

; Preserve cc65's 8-bit register widths. A/X holds the little endian
; offset in the PC-derived strength table, which lives outside bank $00.
.segment "LOOKUP"
.export scores
scores: .incbin "build/scores.bin"
.segment "COMBAT"
.export _scoreAt
_scoreAt:
    xba
    txa
    xba
    rep #$30
    tax
    sep #$20
    lda _playerSide
    beq :+
    lda f:redScores,x
    bra :++
:   lda f:scores,x
:
    sep #$10
    ldx #$00
    rts

.include "terrain.s"
.include "presentation.s"
