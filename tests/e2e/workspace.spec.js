import { test, expect } from '@playwright/test';

async function login(page) {
  await page.goto('/');
  await page.getByLabel('演示访问码', {exact:true}).fill('demo-2026');
  await page.getByRole('button', {name:'进入工作台'}).click();
  await expect(page.getByRole('navigation', {name:'主导航'})).toBeVisible();
}

test('enterprise workspace normal content-to-conversation path', async ({page}) => {
  const errors=[];
  page.on('pageerror', e => errors.push(e.message));
  await login(page);
  await page.getByRole('button',{name:'生成内容草稿'}).click();
  await expect(page.getByRole('button',{name:'人工确认并批准'})).toBeEnabled();
  await page.getByRole('button',{name:'人工确认并批准'}).click();
  await expect(page.getByRole('button',{name:'模拟发布',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'模拟发布',exact:true}).click();
  await page.getByRole('button',{name:'模拟客户咨询',exact:true}).last().click();
  await expect(page.getByRole('heading',{name:'客户接待',exact:true})).toBeVisible();
  await page.getByLabel('模拟客户消息',{exact:true}).fill('我们是物业采购，需要200瓶，请问起订量？');
  await page.getByRole('button',{name:'记录消息',exact:true}).click();
  await expect(page.locator('.message.assistant').last()).toContainText('100');
  await page.getByRole('link',{name:'结果看板'}).click();
  await expect(page.getByRole('heading',{name:'结果看板',exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByRole('navigation',{name:'主导航'})).toBeVisible();
  expect(errors).toEqual([]);
});

test('lead qualification and deal update the same metric dataset', async ({page}) => {
 await login(page);
 await page.getByRole('button',{name:'恢复基线',exact:true}).click();
 await page.getByRole('button',{name:'确认恢复基线',exact:true}).click();
 await expect(page.getByText('已恢复基线并开始新轮次')).toBeVisible();
 await page.getByRole('link',{name:'咨询与线索'}).click();
 const row=page.locator('tr').filter({hasText:'contact-demo-05'});
 await row.getByRole('button',{name:'确认线索'}).click();
 const drawer=page.getByRole('dialog');
 for(const name of ['联系标识已确认','有明确采购需求','属于本场景服务范围']) {
   const checkbox=drawer.getByRole('checkbox',{name,exact:true});
   if(!await checkbox.isChecked()) await drawer.locator('.el-checkbox').filter({hasText:name}).click();
   await expect(checkbox).toBeChecked();
 }
 await drawer.getByRole('textbox').fill('已人工确认物业采购需求');
 await drawer.getByRole('button',{name:'确认有效并创建跟进'}).click();
 await expect(page.getByText('线索判断与跟进任务已更新')).toBeVisible();
 await drawer.getByRole('button',{name:'关闭此对话框'}).click();
 await page.getByRole('link',{name:'跟进台'}).click();
 const task=page.locator('.task-row').last();
 await task.getByRole('textbox').fill('已核验资料并完成模拟报价跟进');
 await task.getByRole('button',{name:'记录并完成跟进'}).click();
 await page.locator('.deal-form .el-select').click();
 await page.getByRole('option').filter({hasText:'contact-demo-05'}).click();
 await expect(page.getByRole('spinbutton',{name:'签约金额（元）'})).toHaveJSProperty('value','3000.00');
 expect(await page.getByRole('spinbutton',{name:'签约金额（元）'}).evaluate(el=>el.validity.valid)).toBe(true);
 const [signed] = await Promise.all([page.waitForResponse(r=>r.url().endsWith('/leads/lead-05/deals') && r.request().method()==='POST',{timeout:8000}),
 await page.locator('.deal-form').getByRole('button',{name:'确认录入模拟签约'}).click()]);
 expect(signed.status(), await signed.text()).toBe(200);
 await page.getByRole('link',{name:'结果看板'}).click();
 await expect(page.locator('.ledger')).toContainText('5 条');
 await expect(page.locator('.metric-card').filter({hasText:'签约达成率'})).toContainText('50.00%');
});

test('workspace responsive shell has no document overflow', async ({page})=>{
 await login(page);
 for(const width of [1440,1024,768,390]) {
   await page.setViewportSize({width,height:900});
   await expect(page.getByRole('heading',{name:'内容工作台',exact:true})).toBeVisible();
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();
 }
});

test('analysis renders charts and downloads a Power BI snapshot', async ({page}) => {
  await login(page);
  await page.getByRole('link',{name:/经营分析/}).click();
  await expect(page.getByRole('heading',{name:'业务阶段漏斗'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'渠道贡献'})).toBeVisible();
  await expect(page.locator('svg, canvas').filter({visible:true}).first()).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button',{name:/导出 Power BI 数据包/}).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/powerbi.*\.zip$/i);
  expect(await download.failure()).toBeNull();
});
