// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
/* test.c -- SoC v1 directed tests (build one per TEST=n, see Makefile).
 * Runs on the sw/ BSP: exceptions, PLIC sources and CLINT interrupts reach
 * the handlers below through bsp_trap_dispatch. */
#include "soc_test.h"
extern void misload_fn(volatile uint32_t *);
extern char misload_insn[], misload_resume[];
extern void stubload_fn(volatile uint32_t *);
extern char stubload_insn[], stubload_resume[];
extern void misstore_fn(volatile uint32_t *);
extern char misstore_insn[], misstore_resume[];
volatile unsigned count, last_cause, last_pc, irq_id;
volatile unsigned initialized_data=0x13579bdf;
volatile unsigned expect_cause, expect_pc, resume_pc;
static uint32_t scratch[4];
static uint32_t on_exception(uint32_t cause, uint32_t pc, uint32_t tval) {
 (void)tval; last_cause=cause; last_pc=pc;
 if(cause != expect_cause || pc != expect_pc) FAIL(0x101);
 count++; return resume_pc;
}
static void on_external(uint32_t id, void *arg) {   /* BSP claims before, completes after */
 (void)arg; last_cause=MCAUSE_MEI; irq_id=id; count++;
#if TEST == 3
 if(id==1) { unsigned v=UART->RXDATA; if((v&255)!=0x55) FAIL(0x102); UART->IE=0; }
#elif TEST == 4
 if(id==4) GPIO->IS=1;
#elif TEST == 5 || TEST == 14
 if(id==5) TIMER->CH_IS0=1;
#elif TEST == 8
 if(id==8) { BERR_IE=0; }
#elif TEST == 12
 if(id==7) { CAN->INT_EN=0; }
#endif
}
static void on_soft(void)  { last_cause=MCAUSE_MSI; count++; }            /* BSP clears msip */
static void on_timer(void) { last_cause=MCAUSE_MTI; count++; REG(CLINT+0x4004)=0xffffffffu; }
void test_plic_enable(unsigned id) { CHECK(bsp_irq_register(id, on_external, 0, 1) == HAL_OK, 0x104); }
static void spin(unsigned n) { while(n--) __asm__ volatile("nop"); }
int main(void) {
 bsp_set_exception_handler(on_exception); bsp_set_soft_handler(on_soft); bsp_set_timer_handler(on_timer);
#if TEST == 1
 CHECK(initialized_data==0x13579bdf && count==0,20); volatile uint32_t *p=scratch; *p=0x12345678; CHECK(*p==0x12345678,1); ((volatile uint8_t*)p)[1]=0xab; CHECK(*p==0x1234ab78,2); ((volatile uint16_t*)p)[1]=0xcdef; CHECK(*p==0xcdefab78,3);
 expect_cause=4; expect_pc=(uint32_t)misload_insn; resume_pc=(uint32_t)misload_resume;
 misload_fn(p); CHECK(count==1,4); expect_cause=6; expect_pc=(uint32_t)misstore_insn; resume_pc=(uint32_t)misstore_resume; misstore_fn(p); CHECK(count==2,19); done();
#elif TEST == 2
 UART->BAUD=3; UART->CTRL=13; const char *s="Magpie UART OK\n"; while(*s) { while(UART->STATUS&1) {} UART->TXDATA=*s++; } while(!(UART->STATUS&2) || (UART->STATUS&16)) {} done();
#elif TEST == 3
 plic_enable_src(1); UART->BAUD=3; UART->CTRL=0x8f; UART->IE=2; interrupts(1<<11); UART->TXDATA=0x55; for(unsigned i=0;i<20000 && !count;i++) spin(1); CHECK(count==1 && irq_id==1,5); done();
#elif TEST == 4
 GPIO->OE=0x55; GPIO->DOUT=0xa5; CHECK(GPIO->OE==0x55 && GPIO->DOUT==0xa5,6); CHECK((GPIO->DIN&1)==0,7); plic_enable_src(4); GPIO->ITYPE=1; GPIO->IPOL=1; GPIO->IS=1; GPIO->IE=1; interrupts(1<<11); GPIO->DOUT_SET=0x100; for(unsigned i=0;i<20000 && !count;i++) spin(1); CHECK(count==1 && irq_id==4 && (GPIO->DIN&1),8); done();
#elif TEST == 5
 plic_enable_src(5); interrupts(1<<11); TIMER->CH_LOAD0=2000; TIMER->CH_CTRL0=9; for(unsigned i=0;i<30000 && count<3;i++) spin(1); CHECK(count>=3 && irq_id==5,9); TIMER->CH_CTRL0=0; TIMER->CH_IS0=1; spin(100); count=0; TIMER->CH_LOAD0=1000; TIMER->CH_CTRL0=11; for(unsigned i=0;i<20000 && !count;i++) spin(1); CHECK(count==1,10); spin(3000); CHECK(count==1,11); done();
#elif TEST == 6
 if(MARK==0xdead1234) { CHECK((RST_CAUSE&2)!=0,21); RST_CAUSE=2; CHECK((RST_CAUSE&2)==0,22); done(); } if(MARK==0xfeed1234) FAIL(18); MARK=0xfeed1234; WDT->LOAD=12000; WDT->CTRL=5; for(unsigned i=0;i<5;i++){ spin(200); WDT->FEED=0xfeedc0de; } MARK=0xdead1234; for(;;) {}
#elif TEST == 7
 interrupts((1<<3)|(1<<7)); REG(CLINT)=1; for(unsigned i=0;i<20000 && count<1;i++) spin(1); CHECK(count==1 && last_cause==0x80000003u,12); REG(CLINT+0x4000)=REG(CLINT+0xbff8)+1000; REG(CLINT+0x4004)=0; for(unsigned i=0;i<20000 && count<2;i++) spin(1); CHECK(count==2 && last_cause==0x80000007u,13); done();
#elif TEST == 8
 volatile uint32_t v=REG(0x30000000u); (void)v; spin(100);
 CHECK((BERR_STAT&0x37)==0x31,30); CHECK(BERR_ADDR==0x30000000u,31);
 BERR_STAT=9; CHECK((BERR_STAT&9)==0,32);
 REG(0x30000004u)=0x1234; spin(100);
 CHECK((BERR_STAT&0x37)==0x33,33); CHECK(BERR_ADDR==0x30000004u,34);
 BERR_STAT=9; CHECK((BERR_STAT&9)==0,35);
 plic_enable_src(8); BERR_IE=1; interrupts(1<<11);
 v=REG(0x30000008u); (void)v;
 for(unsigned i=0;i<20000 && !count;i++) spin(1);
 CHECK(count && irq_id==8,36); CHECK((BERR_STAT&0x37)==0x31 && BERR_ADDR==0x30000008u,37);
 BERR_STAT=9; CHECK((BERR_STAT&9)==0,38); done();
#elif TEST == 9
 plic_enable_src(4); GPIO->ITYPE=0; GPIO->IPOL=1; GPIO->IE=1; GPIO->DOUT_SET=0x100; spin(1000); unsigned id=REG(PLIC+0x200004); CHECK(id==4,15); REG(PLIC+0x200004)=id; spin(500); CHECK((GPIO->IS&1)!=0,16); CHECK(REG(PLIC+0x200004)==4,17); done();
#elif TEST == 10
 SPI->CLKDIV=15; SPI->CS=1; SPI->CTRL=3; SPI->TXDATA=0xa6;
 for(unsigned i=0;i<20000 && !(SPI->STATUS&8);i++) spin(1);
 CHECK(SPI->STATUS&8,40); CHECK((SPI->RXDATA&255)==0x3c,41); done();
#elif TEST == 11
 I2C->CLKDIV=61; I2C->CTRL=1;
 I2C->CMD=0x1a0; I2C->CMD=0x10; I2C->CMD=0x25a;
 for(unsigned i=0;i<50000 && !(I2C->INT_STAT&0x10);i++) spin(1);
 CHECK((I2C->INT_STAT&0x14)==0x10,50); I2C->INT_STAT=0x10;
 I2C->CMD=0x1a0; I2C->CMD=0x10; I2C->CMD=0x1a1; I2C->CMD=0xe00;
 for(unsigned i=0;i<50000 && !(I2C->INT_STAT&0x10);i++) spin(1);
 CHECK((I2C->INT_STAT&0x14)==0x10,51); CHECK((I2C->RXDATA&255)==0x5a,52); I2C->INT_STAT=0x10;
 I2C->CMD=0x146;
 for(unsigned i=0;i<50000 && !(I2C->INT_STAT&4);i++) spin(1);
 CHECK(I2C->INT_STAT&4,53); done();
#elif TEST == 12
 plic_enable_src(7); CAN->BTR=0x001c0001; CAN->CTRL=4; CAN->TX_ID=0x123u<<18; CAN->TX_CTRL=4; CAN->TX_D0=0x78563412; CAN->INT_EN=1; interrupts(1<<11); CAN->CMD=1;
 for(unsigned i=0;i<50000 && !count;i++) spin(1);
 CHECK(count && irq_id==7,60); CHECK(CAN->STATUS&0x80,61); CHECK(CAN->RX_ID==(0x123u<<18),62); CHECK((CAN->RX_CTRL&15)==4 && CAN->RX_D0==0x78563412,63); done();
#elif TEST == 14
 plic_enable_src(5); interrupts(1<<11);
 REG(0x10007010u)=1; CHECK(REG(0x10007010u)==1,80);
 TIMER->CH_LOAD0=3000; TIMER->CH_CTRL0=11;
 __asm__ volatile("wfi" ::: "memory");
 CHECK(count==1 && irq_id==5,81); TIMER->CH_CTRL0=0; done();
#elif TEST == 13
 CHECK(SYSCTL_IPID==0x53590100u,70); CHECK(RST_CAUSE&1,71); RST_CAUSE=1; CHECK(!(RST_CAUSE&1),72); done();
#elif TEST == 15
 /* Safety: memory ECC (inject / correct / detect) and lockstep self-test + safety reset.
  * Adapts to the build: SAFETY_STAT[9] = lockstep present, [10] = ECC present. */
 #define SC(o) REG(SOC_SYSCTL_BASE + (o))
 volatile uint32_t *w = (volatile uint32_t *)0x20001000u; volatile uint8_t *b = (volatile uint8_t *)0x20001000u;
 uint32_t st = SC(0x18);
 if (MARK == 0x5afe0001u) {                       /* second boot, after the safety reset */
   CHECK(RST_CAUSE & 8u, 90); CHECK(SC(0x18) & 1u, 91);
   SC(0x18) = 3u; RST_CAUSE = 8u; CHECK(!(SC(0x18) & 3u), 92); CHECK(!(RST_CAUSE & 8u), 93); done();
 }
 SC(0x14) = 0u;                                   /* major errors: flag only, no reset */
 CHECK(!(SC(0x14) & 1u), 79);
 if (st & 0x400u) {
   SC(0x2c) = 1u; *w = 0x12345678u; SC(0x2c) = 0u;            /* store with one flipped bit */
   CHECK(*w == 0x12345678u, 80); CHECK((SC(0x20) & 7u) == 5u, 81); CHECK(SC(0x24) == 0x1000u, 82); CHECK(SC(0x28) == 1u, 83);
   b[1] = 0xabu;                                              /* read-modify-write repairs the word */
   CHECK(SC(0x28) == 2u, 84); CHECK(*w == 0x1234ab78u, 85); CHECK(SC(0x28) == 2u, 86);
   SC(0x20) = 3u; SC(0x28) = 0u; CHECK(!(SC(0x20) & 3u), 87); CHECK(!(SC(0x18) & 2u), 88);
   SC(0x2c) = 2u; *w = 0xcafef00du; SC(0x2c) = 0u;            /* two flipped bits: uncorrectable */
   (void)*w; CHECK(SC(0x20) & 2u, 89); CHECK(SC(0x18) & 2u, 74);
   *w = 0u; CHECK(*w == 0u, 75); SC(0x20) = 3u; SC(0x18) = 2u; CHECK(!(SC(0x18) & 2u), 76);
 }
 if (st & 0x200u) {
   CHECK(SC(0x18) & 0x100u, 94);                              /* comparison is running */
   SC(0x1c) = 1u; CHECK(SC(0x18) & 1u, 95);                   /* self-test raises the flag */
   SC(0x1c) = 2u; SC(0x18) = 1u; CHECK(!(SC(0x18) & 1u), 96); /* clear checker, then the flag */
   MARK = 0x5afe0001u; SC(0x14) = 1u; SC(0x1c) = 1u;          /* now with reset enabled */
   for (;;) {}
 }
 done();
#endif
}
