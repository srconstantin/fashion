import json
import os
import re
from collections import Counter
from urllib.parse import urljoin

import requests
import base64
from bs4 import BeautifulSoup

import time
import pickle 



def get_api_key():
    """ Retrieve API key safely """
    try:
        return os.environ['OPEN_AI_API_KEY']
    except KeyError:
        raise KeyError("API key not found. Please set the OPEN_AI_API_KEY environment variable.")



def get_all_links(url):
  response = requests.get(url)
    # Parse the content of the request with BeautifulSoup\n"
  soup = BeautifulSoup(response.content, 'html.parser')
  # Find all <a> tags, which contain links
  links = soup.find_all('a')
   # Extract the href attribute from each link
  urls = []
  for link in links:
      href = link.get('href')
      if href:
  # Join relative URLs with the base URL\n",
          full_url = urljoin(url, href)
   #adjustment for the Vogue site to include only collections
          if full_url[0:len(url)] == url:
              urls.append(full_url)

   #adjustment for the Vogue site to include only distinct collections
  urls = [url for url in urls if '#' not in url]
  urls = list(set(urls))
  return urls

def get_image_urls(url):
  try:
      response = requests.get(url)
      response.raise_for_status()  # Raise an exception for non-2xx status codes

      match = re.search(r'window\.__PRELOADED_STATE__ = ({.*?});', response.text, re.DOTALL)
      if match:
          preloaded_state = match.group(1)
          data = json.loads(preloaded_state)

          galleries = data['transformed']['runwayShowGalleries']['galleries']
          if galleries:
              items = galleries[0]['items']
              image_urls = [item['image']['sources']['sm']['url'] for item in items]
              return image_urls
          else:
              return ["No galleries found"]
      else:
          return ["JSON data not found in the response"]

  except requests.exceptions.RequestException as e:
      return ["Error occurred while making the request" + str(e)]


def get_all_image_urls(url):
  urls = get_all_links(url)
  image_urls = []
  for url in urls:
    image_urls.extend(get_image_urls(url))
  return image_urls

def base64encode(image_url):

    max_retries = 3
    retry_delay = 5 #seconds
    for attempt in range(max_retries):
        try:
            response = requests.get(image_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"})
            response.raise_for_status()

            try:

                if response.status_code == 200:
                    image_bytes = response.content
                    base64_bytes = base64.b64encode(image_bytes)
                    base64_string = base64_bytes.decode('utf-8')
        
                    return base64_string
                else:
                    return None
            except json.JSONDecodeError as json_err:
                print(f"Request failed for URL {image_url}: {req_err}")
                print(f"Retrying in {retry_delay} seconds...")
                print(f"JSONDecodeError for URL {image_url}: {json_err}")
                return None


        except requests.exceptions.RequestException as req_err:
            print("Request failed for URL {image_url}: {req_err}")
            if attempt < max_retries - 1:
                print("Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
            else:
                print("Max retries reached. Skipping this URL.")
                return None
    

def processimage(image_url):

    api_key = get_api_key()

    base64_string = base64encode(image_url)
    if base64_string == None:
        return ''
    
    if base64_string is not None:
                  
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        payload = {
            "model":
            "gpt-5",
            "messages": [{
            "role":
            "user",
            "content": [
                {"type":
                "text",
                "text":
                "Give a bulleted list of the specific shades of color present in this outfit."
            }, {
                "type": "image_url",
                "image_url": {
                "url": f"data:image/jpeg;base64,{base64_string}"
                    }
                }]
            }],
            "max_completion_tokens": 300,
            "reasoning_effort": "minimal"
            }

        try:
            response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
            #print(f"Status code: {response.status_code}")
            #print(f"Raw response text: {response.text[:500]}")
            myjson = response.json()
            #print(f"Full JSON: {myjson}")
    
            if 'choices' in myjson and len(myjson['choices']) > 0:
                content = myjson['choices'][0]['message']['content']
                #print(f"Extracted content: '{content}'")
            elif 'error' in myjson:
                print(f"API error: {myjson['error']}")
                content = ''
            else:
                print(f"Unexpected structure: {myjson.keys()}")
                content = ''
        except Exception as e:
            print(f"Exception thrown: {type(e).__name__}: {e}")
            content = ''

        return content

def cleancolor(colortext):
    api_key = get_api_key()
    headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }
    payload = {
        "model":
        "gpt-4o",
        "messages": [{
            "role":
            "user",
            "content": [{
                "type":
                "text",
                "text":
                "Please extract all the color names from the following text, and return a comma-separated list of ONLY the color names in the text. If a color name appears multiple times, repeat it for each time it appears in the text. Only use lower-case letters." + colortext
                }]
            }]
        }
    response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
    myjson = response.json()
    if 'choices' in myjson and len(myjson['choices']) > 0:
        content = myjson['choices'][0]['message']['content']
    else:
        content = ''

    return content

def save_checkpoint(processed_urls, colorlist, colorcounts, checkpoint_file):
    with open(checkpoint_file, 'wb') as f:
        pickle.dump((processed_urls, colorlist, colorcounts), f)

def load_checkpoint(checkpoint_file):
    if os.path.exists(checkpoint_file):
        with open(checkpoint_file, 'rb') as f:
            return pickle.load(f)
    return set(), [], Counter()

def colorlistgenerate(imageurls, checkpoint_file='checkpoint.pkl', batch_size=10):


    processed_urls, colorlist, colorcounts = load_checkpoint(checkpoint_file)


    try:
        for i, image in enumerate(imageurls, start=1):
            yield f"Debug: Processing image {i} of {len(imageurls)}: {image} \n \n"

            if image in processed_urls:
                yield f"Debug: Skipping already processed image {i}: {image}\n\n"
                continue


            content = processimage(image)
            cleancontent = cleancolor(content)
            processed_urls.add(image)
            yield f"Image Contents: {cleancontent}\n\n"

            imagecolors = [color.strip() for color in cleancontent.split(',')]
            colorlist.extend(imagecolors)
            yield f"Processed {i+1} of {len(imageurls)} images\n\n"

            colorcounts = Counter(colorlist)

            if i % batch_size == 0 or i == len(imageurls):
                yield f"Processed { i } images. Saving checkpoint... \n \n"
                save_checkpoint(processed_urls, colorlist, colorcounts, checkpoint_file)
                yield f"Top colors: {colorcounts} \n \n"
            yield f"Debug: Finished processing image {i}\n \n"

    except KeyboardInterrupt:
        yield "\nInterrupted by user. Saving progress...\n\n"

    finally:
        save_checkpoint(processed_urls, colorlist, colorcounts, checkpoint_file)
        yield f"Progress saved. Processed {len(processed_urls)} out of {len(imageurls)} images."
        yield f"Data: Final color counts: {colorcounts}\n \n"

