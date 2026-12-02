# English word wrap for the typesetting engine (component::layout::typesetting).
#
# LineSetting::PunctuationLineWidth (0x804bb838) trims a line that is too wide by taking characters off its
# end, one at a time, and hyphenates runs of letters. This runs first, when the line is too wide:
# - spaces at its end hang past the edge (their width stops counting) if that makes it fit;
# - otherwise the last word and the spaces after it go to the next line (RollbackCharacter), as long as a
#   space or other break point comes before the word; the spaces left at the end then hang.
# A word longer than the line, or a line not ending in a word, is left to the original code.
#
# Hooked at 0x804bb898 (the "b" into PunctuationLineWidth's loop); lives in correctAnswerDumpText, a debug
# function nothing calls. r29 = LineSetting, r31 = SettingParameter, f30 = the loop's width tolerance.
# r26 is free here (the loop sets it before use).

# Addresses come from the linker (tools/patch.py): GetPrev = nw4r::ut::List_GetPrev(list, node), node 0 = last;
# Rollback = LineSetting::RollbackCharacter(SettingParameter&) -> f1 width; LoopTest = the loop's condition.

    .globl _start
_start:
    lfs     f1, 32(r29)             # line width
    lfs     f0, 36(r29)             # maximum
    fadds   f0, f30, f0
    fcmpo   cr0, f1, f0
    ble     done
    fsubs   f3, f1, f0              # f3 = overflow
    fsubs   f2, f1, f1              # f2 = width of the spaces at the end
    addi    r3, r29, 8
    li      r4, 0
    bl      GetPrev
    mr.     r26, r3
    beq     done
spaces:
    mr      r3, r26
    bl      isspace
    cmpwi   r3, 0
    beq     endword
    lfs     f0, 16(r26)
    fadds   f2, f2, f0
    lfs     f0, 24(r26)
    fadds   f2, f2, f0
    addi    r3, r29, 8
    mr      r4, r26
    bl      GetPrev
    mr.     r26, r3
    bne     spaces
    b       done
endword:
    fcmpo   cr0, f2, f3
    cror    eq, gt, eq
    beq     hang                    # the spaces alone make it fit
    mr      r3, r26
    bl      isword
    cmpwi   r3, 0
    beq     done                    # not ending in a word
scan:                               # look back for a break point before the word
    addi    r3, r29, 8
    mr      r4, r26
    bl      GetPrev
    mr.     r26, r3
    beq     done                    # the word fills the line
    bl      isword
    cmpwi   r3, 0
    bne     scan
roll:                               # take everything after the break point off the line
    addi    r3, r29, 8
    li      r4, 0
    bl      GetPrev
    cmpwi   r3, 0
    beq     done
    cmplw   r3, r26
    beq     hang
    mr      r3, r29
    mr      r4, r31
    bl      Rollback
    lfs     f0, 32(r29)
    fsubs   f0, f0, f1
    stfs    f0, 32(r29)
    b       roll
hang:                               # spaces at the end of the line stop counting
    addi    r3, r29, 8
    li      r4, 0
    bl      GetPrev
hang1:
    mr.     r26, r3
    beq     done
    bl      isspace
    cmpwi   r3, 0
    beq     done
    lfs     f0, 32(r29)
    lfs     f1, 16(r26)
    fsubs   f0, f0, f1
    lfs     f1, 24(r26)
    fsubs   f0, f0, f1
    stfs    f0, 32(r29)
    addi    r3, r29, 8
    mr      r4, r26
    bl      GetPrev
    b       hang1
done:
    b       LoopTest

# r3 = Character: 1 for printable ASCII other than space, or a control (tag) character, which stays with its word
isword:
    lbz     r0, 10(r3)
    andi.   r0, r0, 0x80
    bne     yes
    lhz     r4, 8(r3)
    subi    r4, r4, 0x21
    cmplwi  r4, 0x7e - 0x21
    bgt     no
yes:
    li      r3, 1
    blr
no:
    li      r3, 0
    blr

# r3 = Character: 1 for a space
isspace:
    lbz     r0, 10(r3)
    andi.   r0, r0, 0x80
    bne     no
    lhz     r4, 8(r3)
    cmplwi  r4, 0x20
    bne     no
    b       yes
